import pytest
from mistralai import agents

import main


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_CLIENT_API_KEY", raising=False)


async def test_agent_saves_and_lists_assets(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "OUTPUTS_DIR", tmp_path)
    model = agents.testing.ScriptedModel(
        [
            agents.testing.run_typescript(
                'await tools.client.save_asset({name: "storyboard.md", content: "scena 1"});'
                ' return await tools.client.list_assets();'
            ),
            agents.testing.reply("Asset salvato."),
        ]
    )
    state = await main.agent.override(model=model).run("Salva lo storyboard e elenca gli asset.")

    assert isinstance(state, agents.Completed), state
    assert state.text == "Asset salvato."
    assert (tmp_path / "storyboard.md").read_text(encoding="utf-8") == "scena 1"
    names = [call.name for call in state.tool_calls]
    assert names == ["client.save_asset", "client.list_assets"]
    model.assert_consumed()


async def test_image_tool_requires_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ARTISTA_IMAGE_API_URL", raising=False)
    monkeypatch.delenv("ARTISTA_IMAGE_API_KEY", raising=False)
    with pytest.raises(agents.ToolError):
        await main.generate_image("un gatto astronauta")
