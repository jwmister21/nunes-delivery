import json
import re
from datetime import datetime, timezone, timedelta
import requests

class UberDirectError(Exception):
    pass

def normalizar_telefone_br(telefone):
    numeros=re.sub(r"\D","",telefone or "")
    return f"+{numeros}" if numeros.startswith("55") else f"+55{numeros}"

def montar_endereco_uber(rua,numero,complemento,bairro,cidade,estado,cep,pais="BR"):
    if not rua or not numero or not cidade or not estado or not cep:
        raise UberDirectError("Endereço incompleto: rua, número, cidade, estado e CEP são obrigatórios.")
    obj={"street_address":[f"{rua}, {numero}"," - ".join(v for v in (complemento,bairro) if v)],"city":cidade,"state":estado,"zip_code":cep,"country":pais}
    return json.dumps(obj,ensure_ascii=False)

class UberDirectClient:
    AUTH_URL="https://auth.uber.com/oauth/v2/token"
    API_URL="https://api.uber.com/v1/customers"
    _token=None; _expira=None
    def __init__(self,client_id,client_secret,customer_id,timeout=20):
        self.client_id=(client_id or "").strip(); self.client_secret=(client_secret or "").strip(); self.customer_id=(customer_id or "").strip(); self.timeout=timeout
        if not self.client_id or not self.client_secret or not self.customer_id:
            raise UberDirectError("Configure UBER_CLIENT_ID, UBER_CLIENT_SECRET e UBER_CUSTOMER_ID no Railway.")
    @staticmethod
    def parse_datetime(v):
        try: return datetime.fromisoformat(v.replace("Z","+00:00")).replace(tzinfo=None) if v else None
        except ValueError: return None
    @staticmethod
    def _validar(r,acao):
        try: d=r.json()
        except ValueError: d={"message":r.text}
        if not r.ok: raise UberDirectError(f"Não foi possível {acao}: HTTP {r.status_code} - {d.get('message') or d.get('error') or d}")
        return d
    def token(self):
        agora=datetime.now(timezone.utc)
        if self.__class__._token and self.__class__._expira and agora<self.__class__._expira: return self.__class__._token
        try: r=requests.post(self.AUTH_URL,data={"client_id":self.client_id,"client_secret":self.client_secret,"grant_type":"client_credentials","scope":"eats.deliveries"},timeout=self.timeout)
        except requests.RequestException as e: raise UberDirectError(f"Falha na autenticação Uber: {e}") from e
        d=self._validar(r,"autenticar na Uber"); self.__class__._token=d.get("access_token"); self.__class__._expira=agora+timedelta(seconds=max(60,int(d.get("expires_in",3600))-300)); return self.__class__._token
    def headers(self): return {"Authorization":f"Bearer {self.token()}","Content-Type":"application/json"}
    def criar_cotacao(self,pickup_address,dropoff_address,pickup_latitude=None,pickup_longitude=None):
        p={"pickup_address":pickup_address,"dropoff_address":dropoff_address}
        if pickup_latitude is not None and pickup_longitude is not None: p.update(pickup_latitude=pickup_latitude,pickup_longitude=pickup_longitude)
        try: r=requests.post(f"{self.API_URL}/{self.customer_id}/delivery_quotes",json=p,headers=self.headers(),timeout=self.timeout)
        except requests.RequestException as e: raise UberDirectError(f"Falha ao cotar Uber: {e}") from e
        return self._validar(r,"calcular a entrega")
    def criar_entrega(self,**dados):
        try: r=requests.post(f"{self.API_URL}/{self.customer_id}/deliveries",json={k:v for k,v in dados.items() if v is not None},headers=self.headers(),timeout=self.timeout)
        except requests.RequestException as e: raise UberDirectError(f"Falha ao solicitar Uber: {e}") from e
        return self._validar(r,"solicitar o entregador")
