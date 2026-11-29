import os

import gradio as gr
import requests
from dotenv import load_dotenv

load_dotenv()
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")


def send_message(
    message: str, max_new_tokens: int, temperature: float, top_p: float
) -> tuple[str, str, str, str]:
    if not message.strip():
        raise gr.Error("Enter a message first.")
    try:
        result = requests.post(
            f"{API_URL}/v1/chat",
            json={
                "message": message,
                "max_new_tokens": int(max_new_tokens),
                "temperature": temperature,
                "top_p": top_p,
            },
            timeout=300,
        )
        result.raise_for_status()
    except requests.RequestException as exc:
        raise gr.Error(f"Could not reach the API at {API_URL}: {exc}") from exc

    payload = result.json()
    details = (
        f"Request ID: {payload['request_id']} | "
        f"Input tokens: {payload['input_tokens']} | "
        f"Output tokens: {payload['output_tokens']} | "
        f"Latency: {payload['latency_ms']:.2f} ms"
    )
    return payload["response"], payload["safety_notice"], details, payload["request_id"]


def send_feedback(request_id: str, rating: int) -> str:
    if not request_id:
        raise gr.Error("Generate a response before submitting feedback.")
    try:
        result = requests.post(
            f"{API_URL}/v1/feedback",
            json={"request_id": request_id, "rating": int(rating)},
            timeout=30,
        )
        result.raise_for_status()
    except requests.RequestException as exc:
        raise gr.Error(f"Could not submit feedback to the API: {exc}") from exc
    return "Thank you. Your rating was recorded."


with gr.Blocks(title="Supportive Chat Prototype") as demo:
    gr.Markdown("# Supportive Chat Prototype\nFor testing only; not professional mental health care.")
    message = gr.Textbox(label="What's on your mind?", lines=5, max_lines=10)
    with gr.Row():
        max_new_tokens = gr.Slider(1, 160, value=80, step=1, label="Maximum response tokens")
        temperature = gr.Slider(0, 1.5, value=0.7, step=0.1, label="Temperature")
        top_p = gr.Slider(0.1, 1, value=0.9, step=0.05, label="Top-p")
    submit = gr.Button("Generate supportive message", variant="primary")
    response = gr.Textbox(label="Response", lines=4)
    safety_notice = gr.Markdown()
    details = gr.Textbox(label="Request metrics", interactive=False)
    request_id = gr.State("")
    submit.click(
        send_message,
        inputs=[message, max_new_tokens, temperature, top_p],
        outputs=[response, safety_notice, details, request_id],
    )
    with gr.Row():
        rating = gr.Slider(1, 5, value=5, step=1, label="Rate this response")
        feedback_button = gr.Button("Submit rating")
    feedback_status = gr.Markdown()
    feedback_button.click(
        send_feedback,
        inputs=[request_id, rating],
        outputs=feedback_status,
    )


if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
