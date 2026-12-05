import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.utils import timezone

from cycling.models import ProcessingJob
from cycling.services import claim_job, process_job
from cycling.worker_lock import exclusive_worker


class Command(BaseCommand):
    help = "Procesa la cola local de análisis FIT."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        try:
            with exclusive_worker():
                ProcessingJob.objects.filter(state="running").update(
                    state="pending", progress=0, updated_at=timezone.now())
                self.run_queue(options["once"])
        except RuntimeError as error:
            raise CommandError(str(error)) from error

    def run_queue(self, once: bool):
        while True:
            close_old_connections()
            job = claim_job()
            if job:
                process_job(job)
            if once:
                return
            if not job:
                time.sleep(1)
