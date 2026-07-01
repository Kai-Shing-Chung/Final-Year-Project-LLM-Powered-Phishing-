import os
import uuid
import re
import markdown as md_lib
from markupsafe import Markup
from flask import Flask, render_template, request, session, redirect, url_for
from openai import OpenAI
from dotenv import load_dotenv
from database import init_db, record_result, get_all_results

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "phishing-sim-dev-secret-2024")

@app.template_filter('markdown')
def markdown_filter(text):
    """Convert markdown text to safe HTML for Jinja2 templates."""
    return Markup(md_lib.markdown(text or ""))

# Initialise the database on startup
init_db()

# ---------------------------------------------------------------------------
# Phishing email scenarios
# ---------------------------------------------------------------------------
SCENARIOS = {
    "scenario_01": {
        "id": "scenario_01",
        "subject": "Urgent: Your Account Has Been Suspended",
        "sender_name": "PayPal Security Team",
        "sender_email": "security@paypa1-support.com",
        "body": """
            <p>Dear Valued Customer,</p>
            <p>We have detected <strong>unusual activity</strong> on your PayPal account.
            To avoid permanent suspension, you must verify your identity within
            <strong>24 hours</strong>.</p>
            <p>Please click the link below to restore access:</p>
            <p style="text-align:center;">
                <a href="#phish-link" id="phish-link" class="phish-link">
                    http://www.paypa1-support.com/verify-account?token=8f3kd92
                </a>
            </p>
            <p>Failure to verify will result in your account being permanently closed
            and any pending funds being held for 180 days.</p>
            <p>Regards,<br>PayPal Security Team<br>
            <small>PayPal, 2211 North First Street, San Jose, CA 95131</small></p>
        """,
        "llm_prompt": """You are a cyber security awareness trainer. A user just clicked a link
in a simulated phishing email. The email claimed to be from PayPal, had the
sender address 'security@paypa1-support.com', used urgent language about
account suspension within 24 hours, and contained a suspicious link to
'http://www.paypa1-support.com/verify-account?token=8f3kd92'.

Provide exactly 5 red flags the user should have noticed. Format each one as:
RED FLAG TITLE: One sentence explanation.

Do not use bullet points, asterisks, or markdown. Do not use any preamble.
Start directly with the first red flag title. Separate each red flag with a blank line."""
    }
}

DEFAULT_SCENARIO = "scenario_01"


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Landing page — introduction and consent."""
    if "session_id" not in session:
        session["session_id"] = str(uuid.uuid4())
    return render_template("index.html")


@app.route("/simulation")
def simulation():
    """Display the simulated phishing email."""
    scenario_id = request.args.get("scenario", DEFAULT_SCENARIO)
    scenario = SCENARIOS.get(scenario_id, SCENARIOS[DEFAULT_SCENARIO])
    session["current_scenario"] = scenario["id"]
    return render_template("simulation.html", scenario=scenario)


@app.route("/action", methods=["POST"])
def action():
    """Handle the user's action (clicked link or reported phishing)."""
    outcome = request.form.get("outcome")
    response_time_ms = request.form.get("response_time_ms", type=int)
    scenario_id = session.get("current_scenario", DEFAULT_SCENARIO)
    session_id = session.get("session_id", str(uuid.uuid4()))

    if outcome == "clicked_link":
        llm_feedback = generate_feedback(scenario_id)
        record_result(
            session_id=session_id,
            email_scenario_id=scenario_id,
            outcome=outcome,
            llm_feedback=llm_feedback,
            response_time_ms=response_time_ms
        )
        session["llm_feedback"] = llm_feedback
        return redirect(url_for("feedback"), 303)

    elif outcome == "reported_phishing":
        record_result(
            session_id=session_id,
            email_scenario_id=scenario_id,
            outcome=outcome,
            response_time_ms=response_time_ms
        )
        return redirect(url_for("success"), 303)

    return redirect(url_for("index"), 303)


@app.route("/feedback")
def feedback():
    """Display LLM-generated red-flag feedback (failure state)."""
    llm_feedback = session.get("llm_feedback", "")
    scenario_id = session.get("current_scenario", DEFAULT_SCENARIO)
    scenario = SCENARIOS.get(scenario_id, SCENARIOS[DEFAULT_SCENARIO])
    feedback_lines = [line.strip() for line in llm_feedback.split("\n") if line.strip()]
    return render_template("feedback.html", feedback_lines=feedback_lines, scenario=scenario)


@app.route("/success")
def success():
    """Display the success page (correct identification)."""
    scenario_id = session.get("current_scenario", DEFAULT_SCENARIO)
    scenario = SCENARIOS.get(scenario_id, SCENARIOS[DEFAULT_SCENARIO])
    return render_template("success.html", scenario=scenario)


@app.route("/reset")
def reset():
    """Clear the session and restart the simulation."""
    session.clear()
    return redirect(url_for("index"))


@app.route("/admin")
def admin():
    """Simple admin dashboard to view all recorded simulation results."""
    results = get_all_results()
    total = len(results)
    clicked = sum(1 for r in results if r["outcome"] == "clicked_link")
    reported = sum(1 for r in results if r["outcome"] == "reported_phishing")
    click_rate = round((clicked / total * 100), 1) if total > 0 else 0
    return render_template(
        "admin.html",
        results=results,
        total=total,
        clicked=clicked,
        reported=reported,
        click_rate=click_rate
    )


# ---------------------------------------------------------------------------
# LLM integration
# ---------------------------------------------------------------------------

def clean_feedback(text: str) -> str:
    """Strip markdown symbols from LLM output so it renders cleanly in HTML."""
    lines = text.split("\n")
    cleaned = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # Remove leading bullet characters
        line = re.sub(r'^[•\-\*]+\s*', '', line)
        # Convert **bold** — explanation  OR  **bold**: explanation
        line = re.sub(r'\*\*(.+?)\*\*\s*[—–-]+\s*', r'\1: ', line)
        line = re.sub(r'\*\*(.+?)\*\*:\s*', r'\1: ', line)
        # Remove any remaining asterisks
        line = re.sub(r'\*+', '', line)
        if line:
            cleaned.append(line)
    return "\n".join(cleaned)


def generate_feedback(scenario_id: str) -> str:
    """Call the OpenAI API and return the red-flag feedback string."""
    scenario = SCENARIOS.get(scenario_id, SCENARIOS[DEFAULT_SCENARIO])
    prompt = scenario["llm_prompt"]

    try:
        # On Render, only OPENAI_API_KEY is set (standard OpenAI endpoint).
        # Locally, OPENAI_API_BASE may also be set for a sandbox proxy.
        client_kwargs = {"api_key": os.environ.get("OPENAI_API_KEY")}
        base_url = os.environ.get("OPENAI_API_BASE")
        if base_url:
            client_kwargs["base_url"] = base_url

        client = OpenAI(**client_kwargs)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a cyber security awareness educator."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=600,
            temperature=0.7
        )
        return clean_feedback(response.choices[0].message.content.strip())
    except Exception as e:
        # Graceful fallback so the app never crashes if the API is unavailable
        return (
            "Suspicious Sender Address: The domain 'paypa1-support.com' uses the number '1' "
            "instead of the letter 'l' to impersonate PayPal.\n"
            "Urgency and Threats: Legitimate companies do not threaten to permanently close "
            "accounts within 24 hours to pressure immediate action.\n"
            "Generic Greeting: The email uses 'Dear Valued Customer' rather than your real name.\n"
            "Suspicious URL: The link points to 'paypa1-support.com', not 'paypal.com'.\n"
            "Unsolicited Request for Action: PayPal never asks you to verify your account "
            "by clicking an email link."
        )


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
