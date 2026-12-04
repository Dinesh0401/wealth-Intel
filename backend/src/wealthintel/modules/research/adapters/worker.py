"""Single job tick. The evaluator is injected; no AI/model execution here."""
from datetime import datetime,timezone
from wealthintel.shared.domain import Invalid
from ..domain import RunState,Coverage
class ResearchWorker:
    def __init__(self,queue,repository,evaluator):
        self.queue=queue;self.repo=repository;self.evaluator=evaluator
    def tick(self):
        lease=self.queue.claim()
        if lease is None:return None
        run=self.repo.get(lease.owner_id,lease.run_id)
        if run is None:raise Invalid("Claimed run missing")
        if run.state==RunState.QUEUED:
            started=run.start(datetime.now(timezone.utc))
            self.repo.compare_and_swap(started,run.version,lease_token=lease.token)
            run=started
        if run.state!=RunState.RUNNING:raise Invalid("Claimed run not executable")
        if lease.recovery_only:
            failed=run.fail(datetime.now(timezone.utc))
            self.repo.compare_and_swap(failed,run.version,lease_token=lease.token)
            return failed
        try:
            coverage,evidence,claims=self.evaluator(run)
            final=run.publish(coverage,evidence,claims,datetime.now(timezone.utc))
        except Exception:
            # No private prompt or provider exception body in queue metadata.
            if lease.attempts<3:self.queue.retry(lease);return run
            final=run.fail(datetime.now(timezone.utc))
        self.repo.compare_and_swap(final,run.version,lease_token=lease.token)
        return final
