"""The dashboard chat's last redraw.

On 2026-11-16 the chat answered "Added as an event on Fri 20 Nov" and the panel stayed on "Reading your calendar and
notes" with no "Add to calendar" button, so nothing was added. `ask()` cleared `chatBusy` and the status after the stream
ended but never redrew, and the confirm buttons are only drawn when `chatBusy` is false. The real `ask()` text is run
here in node with a fake streamed answer.

    python3 -m unittest discover -s tests
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STUBS = r"""
let chat = [], chatBusy = false, chatModel = 'smart';
const draws = [];
const drawChat = () => draws.push({busy: chatBusy, status: chat[chat.length - 1].status ?? null});
const el = {value: '', style: {}, scrollHeight: 0, disabled: false};
const $ = () => el;
const sizeInput = () => {}, sendState = () => {};
const chunks = [new TextEncoder().encode(%s)];
globalThis.fetch = async () => ({ok: true, body: {getReader: () => ({read: async () =>
  chunks.length ? {done: false, value: chunks.shift()} : {done: true}})}});
"""


class LastRedraw(unittest.TestCase):
    def run_ask(self, answer):
        if not shutil.which("node"):
            self.skipTest("node not installed")
        html = (ROOT / "dashboard/index.html").read_text()
        fn = re.search(r"async function ask\(text\) \{.*?\n\}\n", html, re.S).group(0)
        js = STUBS % json.dumps(answer) + fn + "ask('add it').then(() => console.log(JSON.stringify(draws)));"
        return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)

    def test_a_finished_answer_is_drawn_without_the_status_and_with_buttons(self):
        answer = 'Added.\n\nACTION {"kind":"add_event","title":"X","start":"2026-11-20T10:00","summary":"s"}'
        last = self.run_ask(answer)[-1]
        self.assertEqual(last, {"busy": False, "status": None})

    def test_an_empty_answer_also_ends_idle(self):
        self.assertEqual(self.run_ask("")[-1]["busy"], False)


if __name__ == "__main__":
    unittest.main()
