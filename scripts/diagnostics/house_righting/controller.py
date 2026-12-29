"""Joint feedback used by the tracked upright push. No simulator state except q and qd."""
import numpy as np
from . import geometry as p

def check(ok, msg):
    if not ok:
        raise ValueError(msg)


class Controller:
    """Damp tracking error using only the arm's measured angles and joint rates."""
    def __init__(self,q0):
        self.ref=np.array(q0[:7],float)
        self.target=self.ref.copy()
        self.speed=np.zeros(7)
        self.clips=0

    def update(self,ref,q9,qd9):
        # Approximate inverse response from pre-contact and free-return samples of run01.
        ref=np.asarray(ref,float)
        v=(ref-self.ref)*60
        dv=v-self.speed
        joints=np.array([1,3,5])
        mass=np.array([[1.32,-.53,-.07],[-.53,.90,.085],[-.07,.085,.06]])
        u=ref.copy()
        u[joints]=self.ref[joints]+.05*self.speed[joints]+mass@dv[joints]
        u[[1,3]]+=np.array([.13,.085])*(self.speed[[1,3]]-np.asarray(qd9)[[1,3]])
        u[[1,3]]+=.30*(self.ref[[1,3]]-np.asarray(q9)[[1,3]])
        # Limit the motion of position commands, never the measured articulation.
        clipped=self.target+np.clip(u-self.target,-.995*p.LIMIT/60,.995*p.LIMIT/60)
        if np.max(abs(clipped-u))>1e-6:
            self.clips+=1
        check(np.all(clipped>p.arm._LOW) and np.all(clipped<p.arm._HIGH),"Joint target limit")
        self.ref=ref.copy()
        self.speed=v
        self.target=clipped
        return np.r_[clipped,1.].astype(np.float32)
