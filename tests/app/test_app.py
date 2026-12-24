from unittest import skip

import pytest

from feeluown.app import create_app, AppMode


@skip("No easy way to simulate QEventLoop.")
def test_create_gui_app():
    pass


@pytest.mark.asyncio
async def test_create_server_app(args, config, noharm):
    config.MODE = AppMode.server
    app = create_app(args, config=config)
    assert app.has_server and not app.has_gui


@pytest.mark.asyncio
async def test_create_cli_app(args_test, config,
                              noharm):
    config.MODE = AppMode.cli
    app = create_app(args_test, config=config)
    assert not app.has_server and not app.has_gui


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "enabled, has_key", [(False, True), (True, False), (True, True)]
)
async def test_internal_ai_requires_opt_in_and_credentials(
    args, config, noharm, mocker, enabled, has_key
):
    assert config.ENABLE_INTERNAL_AI_CLIENT is False
    config.ENABLE_INTERNAL_AI_CLIENT = enabled
    config.ENABLE_AI_STANDBY_MATCHER = True
    config.OPENAI_API_BASEURL = "https://example.invalid"
    config.OPENAI_API_KEY = "test-key" if has_key else ""
    config.OPENAI_MODEL = "test-model"
    ai_module = mocker.Mock()
    mocker.patch.dict("sys.modules", {"feeluown.ai": ai_module})

    app = create_app(args, config=config)

    assert app.library.enable_ai_standby_matcher is enabled
    if enabled and has_key:
        ai_module.AI.assert_called_once_with(app)
        assert app.ai is app.library.ai is ai_module.AI.return_value
    else:
        ai_module.AI.assert_not_called()
        assert app.ai is app.library.ai is None
