from app.apps.kit import AppContext
from app.apps.music import MusicPage
from app.plugins.api import Plugin as PluginBase


class Plugin(PluginBase):
    def create_app_view(self, parent=None):
        ctx = AppContext(self.services.resolve("database"), self.services.resolve("state_manager"), "media_center")
        return MusicPage(ctx, parent)
