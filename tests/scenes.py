"""Exercise OBS scene discovery without changing a real broadcast."""
from pathlib import Path
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Windows"))
from obs import ObsController, ObsError


def test_scenes():
    names = ["Oyun 🎮", "Mola", "Özel: <1>", "stop", "Starting Soon"]
    writes = []

    def request(method, data=None):
        if method == "GetSceneList":
            return dict(currentProgramSceneName=names[-1], scenes=[
                dict(sceneName=name, sceneIndex=i) for i, name in enumerate(names)])
        if method.startswith("Set") or method.startswith("Start") or method.startswith("Stop"):
            writes.append((method, data))
        return {}

    controller = ObsController(connector=Mock())
    with patch.object(controller, "_settings", return_value=(4455, "")), patch("obs.ObsWire") as wire:
        wire.return_value.request.side_effect = request
        state = controller.run()
        assert state["sceneList"] == names[::-1] and not writes
        assert state["scene"] == names[-1]
        for name in names:
            assert controller.run("scene:" + name)["scene"] == name
        assert writes == [("SetCurrentProgramScene", {"sceneName": n}) for n in names]
        names[0] = "Yeni"
        assert "Yeni" in controller.run()["sceneList"]
        count = len(writes)
        try:
            controller.run("scene:Oyun 🎮")
        except ObsError:
            pass
        else:
            raise AssertionError("Removed scene accepted")
        assert len(writes) == count
        assert controller.run("starting")["scene"] == "Starting Soon"


if __name__ == "__main__":
    test_scenes()
    print("OBS scene tests passed")
