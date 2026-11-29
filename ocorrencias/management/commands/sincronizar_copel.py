import time

from django.core.management.base import BaseCommand

from ocorrencias.services import sincronizar_bandeirantes_copel


class Command(BaseCommand):
    help = "Sincroniza as ocorrências de Bandeirantes (PR) a partir dos dados da Copel."

    def add_arguments(self, parser):
        parser.add_argument(
            "--intervalo",
            type=int,
            default=0,
            help="Se > 0, mantém a sincronização em loop a cada N segundos (ex: 900 para 15 min).",
        )

    def handle(self, *args, **options):
        intervalo = options["intervalo"]

        while True:
            try:
                resumo = sincronizar_bandeirantes_copel()
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Copel sincronizada: {resumo['total_bairros']} bairros | "
                        f"{resumo['bairros_sem_energia']} sem energia | "
                        f"+{resumo['criados']} criados, {resumo['atualizados']} atualizados"
                    )
                )
            except Exception as exc:
                self.stderr.write(
                    self.style.ERROR(f"Erro ao sincronizar com a Copel: {exc}")
                )

            if intervalo <= 0:
                break
            time.sleep(intervalo)
