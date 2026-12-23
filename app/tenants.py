"""One TmsClient per tenant, created on first use and reused after that."""

from app.tms_client import TmsClient


class TenantClients:
    def __init__(self, base_url, **client_kwargs):
        self._base_url = base_url
        self._client_kwargs = client_kwargs  # tests pass transport= and sleep= here
        self._clients = {}

    def get(self, tenant):
        """Return the TmsClient for this tenant, using the tenant's own key."""
        if tenant.id not in self._clients:
            self._clients[tenant.id] = TmsClient(tenant.key, self._base_url, **self._client_kwargs)
        return self._clients[tenant.id]

    async def close_all(self):
        for client in self._clients.values():
            await client.close()
        self._clients.clear()
