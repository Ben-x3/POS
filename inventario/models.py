from django.db import models

class Producto(models.Model):
    codigo = models.CharField(max_length=32, unique=True)
    nombre = models.CharField(max_length=120)
    precio = models.FloatField()
    stock = models.IntegerField(default=0)
    stock_minimo = models.IntegerField(default=5)   # <-- asegúralo
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return f"{self.nombre} ({self.codigo})"


class Venta(models.Model):
    fecha = models.DateTimeField(auto_now_add=True)
    total = models.FloatField()
    metodo_pago = models.CharField(
        max_length=20,
        choices=[
            ('efectivo','Efectivo'),
            ('debito','Débito'),
            ('credito','Crédito'),
            ('transfer','Transferencia'),
            ('cajavecina','CajaVecina'),
        ],
        default='efectivo'
    )

    def __str__(self):
        return f"Venta #{self.id} - ${self.total:.0f} ({self.metodo_pago})"


class DetalleVenta(models.Model):
    venta    = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name='items')
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.IntegerField()
    precio_unitario = models.FloatField()
    subtotal = models.FloatField()

    def __str__(self):
        return f"{self.cantidad} x {self.producto.nombre}"
