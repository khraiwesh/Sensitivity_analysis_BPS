# SA Chat Service

Small FastAPI app that answers questions about sensitivity analysis
results. It reads the same JSON the frontend already uses for its charts,
and uses GPT-4o to explain it in plain language.

## Why this is a separate service

The chat used to be a Streamlit app shown in an iframe. Streamlit Cloud
apps go to sleep when nobody visits them, so the chat would sometimes
just stop working. Now it runs as a normal container next to the backend
and frontend, so it is always up when the rest of the app is up.

## Files

- `main.py` - the whole service: FastAPI app, prompt building, OpenAI call
- `requirements.txt` - dependencies

## Endpoints

- `GET /health` - returns `{"status": "healthy"}`
- `POST /chat` - takes the SA results and the chat so far, returns the next reply

Request body:
```json
{
  "sa_results": {
    "is_sobol": true,
    "sobol_results_first_and_total_order": [ ... ]
  },
  "messages": [
    { "role": "user", "content": "..." }
  ]
}
```

Send an empty `messages` list to get the opening summary message for that
SA run.

## Running it

Normally it runs inside Docker, as the `chat` service in
`docker_build/docker-compose.yml` (port 5001). To run it on its own:

```bash
cd chat_service
pip install -r requirements.txt
export OPENAI_API_KEY=sk-your-key-here
uvicorn main:app --reload --port 5001
```

## Config

Needs `OPENAI_API_KEY` as an environment variable. Through Docker Compose
this comes from `docker_build/chat.env`.

## Screenshots

The chat panel next to the Sensitivity Analysis charts:

![SA Assistant opening summary](screenshots/chatbot-ref-1.png)
![SA Assistant follow-up answer](screenshots/chatbot-ref-2.png)
