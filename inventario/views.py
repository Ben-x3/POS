import re
from datetime import datetime, date
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponseBadRequest
from django.utils import timezone
from django.db.models import Sum, Count
from .models import Producto, Venta, DetalleVenta


# ---------- utilidades ----------
def _init_carrito(request):
    if 'carrito' not in request.session:
        request.session['carrito'] = []
    return request.session['carrito']

def _push_alerta(request, msg):
    request.session.setdefault('alertas', [])
    request.session['alertas'].append(msg)
    request.session.modified = True


# ---------- POS principal ----------
def venta_rapida(request):
    carrito = _init_carrito(request)

    # recalcular subtotales
    carrito_calc = []
    for it in carrito:
        carrito_calc.append({
            'id': it['id'],
            'nombre': it['nombre'],
            'precio': it['precio'],
            'cantidad': it['cantidad'],
            'subtotal': it['precio'] * it['cantidad'],
        })

    total = sum(i['subtotal'] for i in carrito_calc)

    # alertas, beep y resultados de búsqueda por nombre (si hubo)
    alertas = request.session.pop('alertas', [])
    beep = request.session.pop('beep', False)
    buscados = request.session.pop('buscados', [])     # ← lista de productos coincidentes
    qbusca = request.session.pop('qbusca', '')         # ← texto buscado

    ctx = {
        'carrito': carrito_calc,
        'total': total,
        'metodos': [
            ('efectivo','Efectivo'),
            ('debito','Débito'),
            ('credito','Crédito'),
            ('transfer','Transferencia'),
            ('cajavecina','CajaVecina'),
        ],
        'alertas': alertas,
        'beep': beep,
        'buscados': buscados,   # ← mostramos sugerencias bajo el input
        'qbusca': qbusca,
    }
    return render(request, 'venta.html', ctx)


# ---------- agregar con control de stock ----------
def agregar_item(request):
    if request.method != 'POST':
        return HttpResponseBadRequest('Método no permitido')

    # 1) atajo: si viene pid (desde sugerencias), agregamos directo por id
    pid = request.POST.get('pid')
    if pid:
        try:
            p = Producto.objects.get(id=int(pid), activo=True)
        except (Producto.DoesNotExist, ValueError):
            _push_alerta(request, "Producto no válido en la selección.")
            return redirect('venta_rapida')
        qty = 1
        codigo = p.codigo
    else:
        # 2) entrada desde el input principal: código o nombre
        raw = (request.POST.get('codigo') or '').strip()
        if not raw:
            return redirect('venta_rapida')

        # detectar cantidad tipo "3*COD" o "COD*3"
        qty = 1
        token = raw
        parts = re.split(r'[*xX]', raw)
        if len(parts) == 2:
            left, right = parts[0].strip(), parts[1].strip()
            if left.isdigit():
                qty = int(left); token = right
            elif right.isdigit():
                qty = int(right); token = left

        # 2.a) intentar como CÓDIGO exacto
        try:
            p = Producto.objects.get(codigo=token, activo=True)
        except Producto.DoesNotExist:
            # 2.b) si no existe código, buscar por NOMBRE (icontains)
            qs = Producto.objects.filter(nombre__icontains=token, activo=True).order_by('nombre')[:30]
            count = qs.count()
            if count == 0:
                _push_alerta(request, f"No se encontró: {token}")
                return redirect('venta_rapida')
            elif count == 1:
                p = qs[0]
            else:
                # guardar sugerencias en sesión para mostrarlas en venta_rapida
                request.session['buscados'] = [
                    {'id': x.id, 'codigo': x.codigo, 'nombre': x.nombre, 'precio': x.precio, 'stock': x.stock}
                    for x in qs
                ]
                request.session['qbusca'] = token
                request.session.modified = True
                _push_alerta(request, f"Se encontraron {count} productos para “{token}”. Selecciona uno.")
                return redirect('venta_rapida')

    # CONTROL DE STOCK
    if p.stock <= 0:
        _push_alerta(request, f"Sin stock: {p.nombre}")
        return redirect('venta_rapida')

    carrito = _init_carrito(request)

    actual_en_carrito = 0
    for it in carrito:
        if it['id'] == p.id:
            actual_en_carrito = it['cantidad']
            break

    disponible = max(0, p.stock - actual_en_carrito)
    if disponible <= 0:
        _push_alerta(request, f"Sin stock disponible para {p.nombre}")
        return redirect('venta_rapida')

    a_sumar = min(qty, disponible)
    if a_sumar < qty:
        _push_alerta(request, f"Solo se agregaron {a_sumar} por stock limitado de {p.nombre}")

    for it in carrito:
        if it['id'] == p.id:
            it['cantidad'] += a_sumar
            request.session.modified = True
            break
    else:
        carrito.append({
            'id': p.id,
            'nombre': p.nombre,
            'precio': p.precio,
            'cantidad': a_sumar,
        })
        request.session.modified = True

    request.session['beep'] = True
    return redirect('venta_rapida')
# ------

def quitar_item(request, idx):
    carrito = _init_carrito(request)
    if 0 <= idx < len(carrito):
        carrito.pop(idx)
        request.session.modified = True
    return redirect('venta_rapida')



# ---------- cobrar ----------
def cobrar(request):
    if request.method != 'POST':
        return HttpResponseBadRequest('Método no permitido')

    metodo = request.POST.get('metodo', 'efectivo')
    carrito = _init_carrito(request)
    if not carrito:
        return redirect('venta_rapida')

    # verificación final de stock
    for it in carrito:
        prod = Producto.objects.get(id=it['id'])
        if it['cantidad'] > prod.stock:
            _push_alerta(request, f"Stock insuficiente para {prod.nombre}")
            return redirect('venta_rapida')

    total = sum(it['precio'] * it['cantidad'] for it in carrito)
    v = Venta.objects.create(fecha=timezone.now(), total=total, metodo_pago=metodo)

    for it in carrito:
        prod = Producto.objects.get(id=it['id'])
        DetalleVenta.objects.create(
            venta=v,
            producto=prod,
            cantidad=it['cantidad'],
            precio_unitario=it['precio'],
            subtotal=it['precio'] * it['cantidad'],
        )
        prod.stock = max(0, prod.stock - it['cantidad'])
        prod.save()

        if hasattr(prod, 'stock_minimo'):
            if prod.stock <= prod.stock_minimo:
                _push_alerta(request, f"{prod.nombre} en bajo stock ({prod.stock} uds.)")

    request.session['carrito'] = []
    return render(request, 'cobrado.html', {'venta': v})


# ---------- historial de ventas ----------
def _parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None

def ventas_listado(request):
    desde = _parse_date(request.GET.get('desde',''))
    hasta = _parse_date(request.GET.get('hasta',''))
    metodo = request.GET.get('metodo','')

    qs = Venta.objects.all().order_by('-fecha')
    if desde: qs = qs.filter(fecha__date__gte=desde)
    if hasta: qs = qs.filter(fecha__date__lte=hasta)
    if metodo: qs = qs.filter(metodo_pago=metodo)

    total_general = qs.aggregate(s=Sum('total'))['s'] or 0
    por_metodo = qs.values('metodo_pago').annotate(monto=Sum('total'), n=Count('id')).order_by('metodo_pago')

    ctx = {
        'ventas': qs,
        'desde': (desde.isoformat() if desde else ''),
        'hasta': (hasta.isoformat() if hasta else ''),
        'metodo': metodo,
        'total_general': total_general,
        'por_metodo': por_metodo,
        'metodos': [
            ('','Todos'),
            ('efectivo','Efectivo'),
            ('debito','Débito'),
            ('credito','Crédito'),
            ('transfer','Transferencia'),
            ('cajavecina','CajaVecina'),
        ]
    }
    return render(request, 'ventas.html', ctx)


# ---------- cierre de caja ----------
def cierre_caja(request):
    hoy = _parse_date(request.GET.get('fecha','')) or date.today()
    qs = Venta.objects.filter(fecha__date=hoy)

    total_general = qs.aggregate(s=Sum('total'))['s'] or 0
    por_metodo = qs.values('metodo_pago').annotate(monto=Sum('total'), n=Count('id')).order_by('metodo_pago')

    ctx = {
        'fecha': hoy.isoformat(),
        'ventas': qs.order_by('-fecha'),
        'total_general': total_general,
        'por_metodo': por_metodo,
    }
    return render(request, 'cierre.html', ctx)


# ---------- búsqueda por nombre ----------
def buscar_productos(request):
    q = (request.GET.get('q') or '').strip()
    resultados = []
    if q:
        resultados = Producto.objects.filter(nombre__icontains=q, activo=True).order_by('nombre')[:30]
    return render(request, 'buscar.html', {'q': q, 'resultados': resultados})

def venta_detalle(request, venta_id):
    v = get_object_or_404(Venta, id=venta_id)
    items = v.items.select_related('producto').all()
    total = sum(i.subtotal for i in items)
    return render(request, 'venta_detalle.html', {'venta': v, 'items': items, 'total': total})
