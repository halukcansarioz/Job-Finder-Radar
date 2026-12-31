import os
import unittest
from unittest.mock import patch

import ai_server


class TestLocalAIServer(unittest.TestCase):
    def test_env_file_is_loaded_before_port_is_read(self):
        with patch.dict(os.environ, {"AI_HOST": "127.0.0.1"}, clear=False):
            os.environ.pop("AI_PORT", None)

            def load_env(_path):
                os.environ["AI_PORT"] = "9123"

            with patch.object(ai_server, "load_dotenv", side_effect=load_env) as load:
                with patch.object(ai_server.uvicorn, "run") as run:
                    ai_server.run()

            load.assert_called_once_with(ai_server.ROOT_DIR / ".env")
            run.assert_called_once_with(
                "src.ai_api:app",
                host="127.0.0.1",
                port=9123,
                reload=False,
                access_log=False,
            )

    def test_server_refuses_public_bind_address(self):
        with patch.dict(os.environ, {"AI_HOST": "0.0.0.0"}, clear=False):
            with patch.object(ai_server, "load_dotenv"):
                with self.assertRaises(SystemExit):
                    ai_server.run()

    def test_server_rejects_invalid_port(self):
        with patch.dict(os.environ, {"AI_HOST": "127.0.0.1", "AI_PORT": "70000"}, clear=False):
            with patch.object(ai_server, "load_dotenv"):
                with self.assertRaises(SystemExit):
                    ai_server.run()


if __name__ == "__main__":
    unittest.main()
