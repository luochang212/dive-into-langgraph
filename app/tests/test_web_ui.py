import asyncio
import gc
import unittest

from utils import web_ui


async def _streaming_dummy(message, history):
    yield "", history


def _blocks_by_type(ui, type_name):
    return [block for block in ui.blocks.values() if type(block).__name__ == type_name]


def _create_test_ui(test_case):
    loops = []
    original_new_event_loop = asyncio.new_event_loop

    def track_new_event_loop():
        loop = original_new_event_loop()
        loops.append(loop)
        return loop

    asyncio.new_event_loop = track_new_event_loop
    try:
        ui = web_ui.create_ui(_streaming_dummy, "Test Tab", "Test App")
    finally:
        asyncio.new_event_loop = original_new_event_loop

    def cleanup():
        ui.close()
        for loop in loops:
            if not loop.is_closed():
                loop.close()
        gc.collect()

    test_case.addCleanup(cleanup)
    return ui


class ButtonStateTests(unittest.TestCase):
    def test_show_stop_button_hides_send_and_shows_stop(self):
        self.assertTrue(hasattr(web_ui, "_show_stop_button"))

        send_update, stop_update = web_ui._show_stop_button()

        self.assertFalse(send_update["visible"])
        self.assertTrue(stop_update["visible"])

    def test_show_send_button_shows_send_and_hides_stop(self):
        self.assertTrue(hasattr(web_ui, "_show_send_button"))

        send_update, stop_update = web_ui._show_send_button()

        self.assertTrue(send_update["visible"])
        self.assertFalse(stop_update["visible"])

    def test_stop_generation_clears_active_typing_indicator(self):
        self.assertTrue(hasattr(web_ui, "_stop_generation"))

        send_update, stop_update, history, msg_update = web_ui._stop_generation(
            [
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": '<span class="typing-indicator"></span>'},
            ]
        )

        self.assertTrue(send_update["visible"])
        self.assertFalse(stop_update["visible"])
        self.assertEqual(history[-1], {"role": "assistant", "content": ""})
        # 取消生成后输入框必须解锁
        self.assertTrue(msg_update["interactive"])

    def test_stop_closes_only_pending_tools_from_current_turn(self):
        older = {
            "role": "assistant",
            "content": "older",
            "metadata": {"title": "old tool", "status": "pending"},
        }
        current = {
            "role": "assistant",
            "content": "input",
            "metadata": {"title": "current tool", "status": "pending"},
        }
        history = [older, {"role": "user", "content": "new"}, current]
        _, _, stopped, _ = web_ui._stop_generation(history)
        self.assertEqual(stopped[0], older)
        self.assertEqual(stopped[2]["metadata"]["status"], "done")
        self.assertEqual(stopped[2]["metadata"]["log"], "已中止")
        self.assertEqual(current["metadata"]["status"], "pending")

    def test_stop_generation_does_not_clear_text_that_mentions_typing_indicator(self):
        _, _, history, _ = web_ui._stop_generation(
            [
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "The CSS class is typing-indicator."},
            ]
        )

        self.assertEqual(
            history[-1],
            {"role": "assistant", "content": "The CSS class is typing-indicator."},
        )


class CreateUiTests(unittest.TestCase):
    def test_create_ui_adds_hidden_stop_button(self):
        ui = _create_test_ui(self)

        buttons = _blocks_by_type(ui, "Button")
        button_values = [button.value for button in buttons]

        self.assertIn("发送", button_values)
        self.assertIn("中止", button_values)

        stop_button = next(button for button in buttons if button.value == "中止")
        self.assertFalse(stop_button.visible)
        self.assertEqual(stop_button.variant, "stop")

    def test_send_events_share_one_cancellable_generation(self):
        ui = _create_test_ui(self)
        textbox = _blocks_by_type(ui, "Textbox")[0]
        send_button, stop_button = _blocks_by_type(ui, "Button")
        generation = next(
            fn
            for fn in ui.fns.values()
            if set(fn.targets) == {(textbox._id, "submit"), (send_button._id, "click")}
        )
        self.assertEqual(generation.trigger_mode, "once")
        self.assertIsNone(generation.concurrency_limit)
        self.assertTrue(
            any(
                fn.targets == [(stop_button._id, "click")] and fn.cancels == [generation._id]
                for fn in ui.fns.values()
            )
        )

    def test_stream_locks_input_and_restores_controls_on_completion(self):
        ui = _create_test_ui(self)
        generation = next(fn for fn in ui.fns.values() if len(fn.targets) == 2)

        async def collect():
            return [update async for update in generation.fn("hello", [])]

        locked, reply = asyncio.run(collect())
        self.assertFalse(locked[0]["interactive"])
        self.assertTrue(locked[3]["visible"])
        self.assertEqual(reply[0]["value"], "")
        cleanup = next(fn for fn in ui.fns.values() if fn.trigger_after == generation._id)
        _, stop, _, textbox = cleanup.fn(reply[1])
        self.assertTrue(textbox["interactive"])
        self.assertFalse(stop["visible"])


if __name__ == "__main__":
    unittest.main()
