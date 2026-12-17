"""Black-76, smile calibration, numerical digitals. All prices USD unless stated."""
import math
from dataclasses import dataclass
import numpy as np
from scipy.optimize import brentq, least_squares
from scipy.stats import norm

YEAR=365.25*86400

def black76(F,K,T,sigma,r=0.,call=True):
    if F<=0 or T<=0 or np.any(np.asarray(K)<=0) or np.any(np.asarray(sigma)<=0): raise ValueError('positive F,K,T,sigma required')
    a=sigma*np.sqrt(T); d1=(np.log(F/K)+.5*a*a)/a; d2=d1-a; D=np.exp(-r*T)
    c=D*(F*norm.cdf(d1)-K*norm.cdf(d2))
    return c if call else c-D*(F-K)

def iv(price,F,K,T,r=0.,call=True):
    D=np.exp(-r*T); lower=D*max((F-K) if call else (K-F),0); upper=D*(F if call else K)
    if not lower < price < upper: raise ValueError('outside no-arbitrage bounds')
    return brentq(lambda s:black76(F,K,T,s,r,call)-price,1e-5,12)

def greeks(F,K,T,sigma,r=0.):
    a=sigma*np.sqrt(T); d1=(np.log(F/K)+.5*a*a)/a; D=np.exp(-r*T)
    c=black76(F,K,T,sigma,r); dt=min(1/365.25,T/2)
    return {'forward_delta':D*norm.cdf(d1),'forward_gamma':D*norm.pdf(d1)/(F*a),'vega_per_vol_point':D*F*norm.pdf(d1)*np.sqrt(T)/100,'theta_per_day':(black76(F,K,T-dt,sigma,r)-c)/(dt*365.25)}

def svi(k,p):
    a,b,rho,m,s=p
    return a+b*(rho*(k-m)+np.sqrt((k-m)**2+s*s))

@dataclass
class Smile:
    F:float
    T:float
    rate:float
    params:list
    strikes:list
    rmse_iv:float
    quote_iv_error:float
    def call(self,k):
        w=svi(np.log(np.asarray(k,dtype=float)/self.F),self.params)
        vol=np.sqrt(w/self.T)
        return black76(self.F,np.asarray(k,dtype=float),self.T,vol,self.rate)
    def digital(self,K):
        low,high=min(self.strikes),max(self.strikes); h=max(1.,K*.002)
        if not low<K-h<K+h<high: raise ValueError('strike outside supported grid')
        discount=math.exp(-self.rate*self.T)
        p=float((self.call(K-h)-self.call(K+h))/(2*h)/discount)
        density=float((self.call(K-h)-2*self.call(K)+self.call(K+h))/(h*h)/discount)
        if not 0<=p<=1 or density< -1e-10: raise ValueError('inconsistent digital/density')
        # Model uncertainty heuristic: vary finite-difference width, compare local smile with constant vol.
        wide=max(h,min(K*.01,(K-low)/2,(high-K)/2))
        p2=(self.call(K-wide)-self.call(K+wide))/(2*wide)/discount
        local_vol=np.sqrt(svi(np.log(K/self.F),self.params)/self.T)
        a=local_vol*np.sqrt(self.T)
        flat=norm.cdf((np.log(self.F/K)-.5*a*a)/a)
        # Heuristic, not a calibrated predictive confidence interval.
        err=min(.5,max(.025,abs(p-p2),abs(p-flat),self.rmse_iv/max(local_vol,.01),self.quote_iv_error/max(local_vol,.01)))
        return {'probability':p,'density':max(density,0),'flat_probability':float(flat),'uncertainty':float(err),'low':max(0,p-err),'high':min(1,p+err)}
    def admissible(self):
        grid=np.linspace(min(self.strikes),max(self.strikes),400)
        c=self.call(grid); slopes=np.diff(c)/np.diff(grid); D=np.exp(-self.rate*self.T)
        return bool(np.all(np.isfinite(c)) and np.min(c-D*np.maximum(self.F-grid,0))>-1e-5 and np.max(c)<D*self.F+1e-5 and np.max(slopes)<1e-6 and np.min(slopes)>-D-1e-6 and np.min(np.diff(slopes))>-1e-7)

def fit_smile(F,T,r,quotes):
    # quotes: strike, mid IV, bid IV, ask IV. Fit total variance on log moneyness.
    quotes=sorted(quotes); K,V,lo,hi=np.array(quotes).T
    if len(set(K))<7 or min(K)>=F or max(K)<=F: raise ValueError('insufficient two-sided strike coverage')
    k=np.log(K/F); w=V*V*T; weights=1/np.maximum(hi-lo,.02); weights/=np.median(weights)
    def transform(z):
        # a is chosen so global min total variance positive; enforce wing slope < 2.
        level,b,rho,m,s=z; return [level-b*s*np.sqrt(1-rho*rho),b,rho,m,s]
    def residual(z):
        p=transform(z)
        return (svi(k,p)-w)*weights
    candidates=[]
    for rho in (-.5,0,.5):
        fit=least_squares(residual,[max(np.median(w),1e-6),.1,rho,0.,.2],bounds=([1e-8,1e-8,-.95,-2,.0001],[10,1,.95,2,3]),max_nfev=1200)
        p=transform(fit.x); pred=np.sqrt(svi(k,p)/T)
        s=Smile(F,T,r,list(p),K.tolist(),float(np.sqrt(np.mean((pred-V)**2))),float(np.median((hi-lo)/2)))
        if s.admissible(): candidates.append(s)
    if not candidates: raise ValueError('SVI fails numerical strike-range no-arbitrage check')
    return min(candidates,key=lambda a:a.rmse_iv)
