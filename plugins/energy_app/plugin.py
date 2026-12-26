from app.apps.energy import EnergyPage
from app.apps.kit import AppContext
from app.plugins.api import Plugin as PluginBase


class Plugin(PluginBase):
    def create_app_view(self, parent=None):
        ctx = AppContext(self.services.resolve("database"), self.services.resolve("state_manager"), "energy_app")
        return EnergyPage(ctx, parent)
