# Ersetzt Ollama in den E2E-Tests. Jede Generierungsstufe bekommt eine feste, gültige Antwort.
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "e2e-fake"


def json_after(prompt: str, marker: str) -> list[dict]:
    start = prompt.index("[", prompt.index(marker))
    return json.JSONDecoder().raw_decode(prompt, start)[0]


def skeleton(prompt: str) -> list[dict]:
    count = int(re.search(r"Gerüst für (\d+)", prompt).group(1))
    return [{"type": "SCQ", "difficulty": ("easy", "medium")[i % 2]} for i in range(count)]


def questions(prompt: str) -> list[dict]:
    return [
        {
            **item,
            "stem": f"Beispielfrage {number}: Was beschleunigt ein Index?",
            "choices": ["Suchen", "Schreiben", "Löschen", "Sichern"],
            "correct_index": 0,
            "rationale": "Ein Index beschleunigt das Suchen.",
        }
        for number, item in enumerate(json_after(prompt, "Rohgerüst"), start=1)
    ]


def duplicate_notes(prompt: str) -> list[dict]:
    listed = prompt.split("Gehe die Fragen")[0]
    return [
        {"number": int(number), "knowledge": f"Wissen {number}", "duplicate_of": None}
        for number in re.findall(r'"number": (\d+)', listed)
    ]


def fact_check(prompt: str) -> list[dict]:
    source = prompt.split("=== UNTERLAGEN (BEGINN) ===")[1].split("=== UNTERLAGEN (ENDE) ===")[0]
    return [
        {"id": item["id"], "status": "supported", "evidence": [source.strip()], "note": "Steht in den Unterlagen."}
        for item in json_after(prompt, "Fragen (JSON):")
    ]


def slide_outline(prompt: str) -> list[dict]:
    count = int(re.search(r"genau (\d+) Folien", prompt).group(1))
    types = ["title", *["content"] * (count - 2), "closing"]
    return [
        {"position": position, "slide_type": slide_type, "title": f"Beispielfolie {position}", "focus": "Indizes"}
        for position, slide_type in enumerate(types, start=1)
    ]


def slides(prompt: str) -> list[dict]:
    return [
        {
            "position": item["position"],
            "slide_type": item["slide_type"],
            "title": item["title"],
            "bullets": ["Indizes beschleunigen das Suchen"] * (1 if item["slide_type"] == "title" else 3),
            "examples": ["Suche nach einer Matrikelnummer"] if item["slide_type"] == "content" else [],
        }
        for item in json_after(prompt, "Gliederungsausschnitt")
    ]


# Erkannt wird die Stufe am festen Text ihrer Vorlage in db-init/.
STAGES = {
    "Erstelle ein Gerüst für": skeleton,
    "Rohgerüst für Prüfungsfragen": questions,
    "Verbessere die folgenden Prüfungsfragen": lambda prompt: json_after(prompt, "Verbessere"),
    "nach doppelten Fragen": duplicate_notes,
    "Du prüfst Prüfungsfragen gegen Unterlagen": fact_check,
    "erstellst die Gliederung der Folien": slide_outline,
    "Du schreibst Folien": slides,
    "Du prüfst Folien": lambda prompt: json_after(prompt, "Folien:"),
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/api/tags":
            self.reply(200, {"models": [{"name": MODEL}]})
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self) -> None:
        prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["prompt"]
        answer = next((stage for text, stage in STAGES.items() if text in prompt), None)
        if self.path != "/api/generate" or answer is None:
            self.log_message("Keine Antwort für: %s", prompt[:200])
            self.reply(500, {"error": "unknown prompt"})
            return
        self.reply(200, {"done": True, "response": json.dumps(answer(prompt), ensure_ascii=False)})

    def reply(self, status: int, body: dict) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 11434), Handler).serve_forever()
