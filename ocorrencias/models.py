from django.db import models


class Ocorrencia(models.Model):
    bairro = models.CharField(max_length=150)
    motivo = models.CharField(max_length=200)
    unidades_afetadas = models.IntegerField()
    energia_ativa = models.BooleanField(default=False)

    def __str__(self):
        estado = "Normalizada" if self.energia_ativa else "Sem energia"
        return f"{self.bairro} - {estado} ({self.motivo})"
