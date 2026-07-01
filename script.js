/**
 * script.js — Phishing Simulation Frontend Logic
 *
 * Responsibilities:
 *  1. Record the page-load timestamp so response_time_ms can be calculated.
 *  2. Handle the consent checkbox gating on the landing page.
 *  3. Intercept the phishing link click and the "Report" button,
 *     inject the response time, then submit the hidden form.
 */

(function () {
    "use strict";

    // Record the time the simulation page was fully loaded
    const pageLoadTime = Date.now();

    // -----------------------------------------------------------------------
    // Landing page — gate the "Start" button behind the consent checkbox
    // -----------------------------------------------------------------------
    const consentCheckbox = document.getElementById("consent-checkbox");
    const startBtn        = document.getElementById("start-btn");

    if (consentCheckbox && startBtn) {
        startBtn.disabled = true;

        consentCheckbox.addEventListener("change", function () {
            startBtn.disabled = !this.checked;
        });
    }

    // -----------------------------------------------------------------------
    // Simulation page — capture user action and submit the hidden form
    // -----------------------------------------------------------------------
    const actionForm      = document.getElementById("action-form");
    const outcomeInput    = document.getElementById("outcome-input");
    const responseTimeInput = document.getElementById("response-time-input");
    const phishLink       = document.getElementById("phish-link");
    const reportBtn       = document.getElementById("report-btn");

    function submitAction(outcome) {
        if (!actionForm) return;
        const elapsed = Date.now() - pageLoadTime;
        outcomeInput.value     = outcome;
        responseTimeInput.value = elapsed;
        actionForm.submit();
    }

    if (phishLink) {
        phishLink.addEventListener("click", function (e) {
            e.preventDefault();
            submitAction("clicked_link");
        });
    }

    if (reportBtn) {
        reportBtn.addEventListener("click", function (e) {
            e.preventDefault();
            submitAction("reported_phishing");
        });
    }

})();
