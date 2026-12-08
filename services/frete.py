import os
import requests
from services.uber_direct import UberDirectError


def distancia_metros(origem, destino):
    import json
    def endereco(valor):
        d = json.loads(valor)
        return ', '.join([*d['street_address'][:1], d['city'], d['state'], d['zip_code'], 'Brasil'])
    chave = os.getenv('GOOGLE_MAPS_API_KEY')
    if not chave:
        raise UberDirectError('Cálculo de distância indisponível. Contate a loja.')
    try:
        r = requests.post('https://routes.googleapis.com/directions/v2:computeRoutes', headers={'X-Goog-Api-Key': chave, 'X-Goog-FieldMask': 'routes.distanceMeters'}, json={'origin': {'address': endereco(origem)}, 'destination': {'address': endereco(destino)}, 'travelMode': 'DRIVE'}, timeout=12)
        r.raise_for_status()
        metros = r.json()['routes'][0]['distanceMeters']
        if not isinstance(metros, int) or metros < 0:
            raise ValueError()
        return metros
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
        raise UberDirectError('Não foi possível calcular a distância. Confira o endereço e tente novamente.')


def calcular_taxa_centavos(metros):
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
    try:
        base = Decimal(os.getenv("FRETE_BASE", "6.00"))
        adicional = Decimal(os.getenv("FRETE_KM_ADICIONAL", "2.50"))
        if not all(v.is_finite() and v >= 0 for v in (base, adicional)):
            raise ValueError()
        valor = base + Decimal(max(0, metros - 3000)) / 1000 * adicional
        return int((valor * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, OverflowError):
        raise UberDirectError("Configuração de frete inválida. Contate a loja.")
