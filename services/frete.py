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
