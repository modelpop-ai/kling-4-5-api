import socket
import unittest
from unittest import mock

import kling45


class Kling45Tests(unittest.TestCase):
    def test_bounds_and_end_image_dependency(self):
        with self.assertRaises(ValueError):
            kling45.build_kling45_payload(prompt="test", duration=3)
        with self.assertRaises(ValueError):
            kling45.build_kling45_payload(prompt="test", duration=46)
        with self.assertRaises(ValueError):
            kling45.build_kling45_payload(prompt="x" * 2501, duration=5)
        with self.assertRaises(ValueError):
            kling45.build_kling45_payload(prompt="test", end_image_url="https://example.com/end.png")

        ok = kling45.build_kling45_payload(
            prompt="continuous 45s shot",
            duration=45,
            start_image_url="https://example.com/start.png",
            end_image_url="https://example.com/end.png",
        )
        self.assertEqual(ok["resolution"], "1080P")
        self.assertEqual(ok["duration"], 45)
        self.assertEqual(ok["start_image_url"], "https://example.com/start.png")
        self.assertEqual(ok["end_image_url"], "https://example.com/end.png")

    def test_download_headers_strip_bearer_off_third_party_cdn(self):
        trusted = kling45.build_download_headers("https://modelpop.dev/v1/media/o/k45.mp4", "sk-secret")
        self.assertEqual(trusted.get("Authorization"), "Bearer sk-secret")
        cdn = kling45.build_download_headers("https://cdn.example-r2.com/k45.mp4", "sk-secret")
        self.assertNotIn("Authorization", cdn)

    def test_socket_timeout_wrapped_as_transient_and_recovered(self):
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError("read timed out")):
            with self.assertRaises(kling45.TransientAPIError):
                kling45._request_json("GET", "https://modelpop.dev/v1/videos/k1", "sk-test")
        with mock.patch("urllib.request.urlopen", side_effect=socket.timeout("timed out")):
            with self.assertRaises(kling45.TransientAPIError):
                kling45._request_json("GET", "https://modelpop.dev/v1/videos/k1", "sk-test")

        calls = {"n": 0}

        def fake_req(method, url, key, payload, idem, timeout):
            calls["n"] += 1
            if method == "POST":
                return {"id": "k_123", "status": "queued"}
            if calls["n"] == 2:
                raise kling45.TransientAPIError("socket timeout")
            return {"id": "k_123", "status": "completed", "video_url": "https://modelpop.dev/v1/media/o/k123.mp4"}

        res = kling45.generate_kling45_video(
            prompt="kyoto steadicam",
            duration=15,
            api_key="sk-test",
            poll_interval=0.0,
            timeout_sec=5.0,
            request_fn=fake_req,
            sleep_fn=lambda _: None,
        )
        self.assertEqual(res["task_id"], "k_123")
        self.assertEqual(res["status"], "completed")

    def test_bounded_timeout_raises_timeout_error(self):
        def always_queued(method, url, key, payload, idem, timeout):
            return {"id": "k_slow", "status": "queued"}

        with self.assertRaises(TimeoutError):
            kling45.generate_kling45_video(
                prompt="slow queue",
                api_key="sk-test",
                poll_interval=0.01,
                timeout_sec=0.02,
                request_fn=always_queued,
            )


if __name__ == "__main__":
    unittest.main()
