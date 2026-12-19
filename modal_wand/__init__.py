from krita import Extension, Krita

from .settings import SettingsDialog


class FuzzyWandExtension(Extension):
    def setup(self):
        pass

    def createActions(self, window):
        launch = window.createAction("modal_wand_start", "Fuzzy Wand", "tools/scripts")
        launch.triggered.connect(self.launch)
        settings = window.createAction("modal_wand_settings", "Fuzzy Wand Settings…", "tools/scripts")
        settings.triggered.connect(self.configure)

    def launch(self):
        from .engine import start_modal
        start_modal()

    def configure(self):
        window = Krita.instance().activeWindow().qwindow()
        dialog = SettingsDialog(window)
        dialog.exec_()
        dialog.deleteLater()


app = Krita.instance()
app.addExtension(FuzzyWandExtension(app))
