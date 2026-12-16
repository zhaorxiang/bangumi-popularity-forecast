"""LEGACY: archived heat/growth benchmark; not the current rating task."""
from datetime import date,datetime,timedelta,timezone
import numpy as np
from legacy_build_experiment_data import at_week
from legacy_run_experiments import crps,project
tz=timezone(timedelta(hours=8))
premiere=date(2026,1,1);cutoff=datetime(2026,1,22,tzinfo=tz)
past={'stamp':cutoff-timedelta(seconds=1),'H':10}
future={'stamp':cutoff+timedelta(seconds=1),'H':9999}
assert at_week([past,future],premiere,3)['H']==10
assert at_week([{'stamp':cutoff-timedelta(days=7)}],premiere,3) is None
assert crps(np.array([2.]),np.array([[2.,2.,2.]]))==0
assert abs(crps(np.array([2.]),np.array([[0.,0.]]))-2)<1e-9
assert np.all(np.array([10.])[:,None]+np.cumsum(project(np.array([[-20.,2.,-10.,5.]]),np.array([10.])),1)>=0)
print('PASS strict as-of timestamp boundaries, missing-week handling, CRPS, nonnegative projected levels')
