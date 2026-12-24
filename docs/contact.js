const endpoint = "https://tsugiito-contact-dev.akuno.workers.dev/contact";
const preview = "https://lepton-2025.tail68a763.ts.net:8702";
const origins = ["https://larc-tsukuba.github.io", "https://akikuno.github.io", "https://lepton-2025.tail68a763.ts.net",
    preview];

// A fresh Turnstile token clears only the notices about the check itself.
// The reason a submission failed stays until the next attempt.
export const checkNotice = text => text.startsWith("Verification is");
// Keep the same address rule as the Worker so the form explains a rejection before sending.
export const validEmail = email => email.length <= 254 &&
    /^[A-Za-z0-9.!#$%&'*+/=?^_{}|~-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,}$/.test(email);
export const sendFailure = status => ({
    400: "Select Edit and check your details.",
    403: "Verification failed. Please verify again.",
    429: "The submission limit has been reached. Please try again later."
})[status] || "Delivery could not be confirmed. Please try again later.";

export function setupContact(link) {
    const local = ["http://localhost:8702", "http://127.0.0.1:8702"].includes(location.origin);
    if (!local && !origins.includes(location.origin)) return;
    const guide = document.querySelector("#contact");
    if (guide) guide.innerHTML = '<h2>Contact</h2><a href="#contact">Open contact form</a>';
    // The inbox and Turnstile accept the HTTPS preview, not a loopback origin.
    if (local) {
        const target = preview + "/guide.html#contact";
        link.href = target;
        if (guide) {
            guide.querySelector("a").href = target;
            const fromHash = () => { if (location.hash === "#contact") location.replace(target); };
            window.addEventListener("hashchange", fromHash);
            fromHash();
        }
        return;
    }
    const dialog = document.createElement("dialog");
    dialog.id = "contact-dialog";
    dialog.setAttribute("aria-labelledby", "contact-heading");
    dialog.innerHTML = `
        <div class="contact-head">
            <h2 id="contact-heading">Contact</h2>
            <button type="button" id="contact-close">Close</button>
        </div>
        <form id="contact-form" method="dialog">
            <label><span>Topic <small>Required</small></span>
                <select name="topic" required>
                    <option value="">Select a topic</option>
                    <option>Using TSUGIITO</option>
                    <option>Data or annotation</option>
                    <option>Report a problem</option>
                    <option>Suggestion</option>
                    <option>Other</option>
                </select>
            </label>
            <label><span>Full name <small>Required</small></span>
                <input name="name" autocomplete="name" placeholder="e.g. Alex Sample" maxlength="100" required>
            </label>
            <label><span>Email <small>Required</small></span>
                <input name="email" type="email" autocomplete="email" placeholder="e.g. alex@example.org" maxlength="254" required>
            </label>
            <label><span>Message <small>Required</small></span>
                <textarea name="message" rows="4" maxlength="2350" placeholder="How can we help?" required></textarea>
            </label>
            <label hidden>Leave blank<input tabindex="-1" name="website" autocomplete="off"></label>
            <div class="contact-actions"><button class="contact-primary">Review message</button></div>
        </form>
        <div id="contact-review" hidden>
            <dl><dt>Topic</dt><dd></dd><dt>Full name</dt><dd></dd>
                <dt>Email</dt><dd></dd><dt>Message</dt><dd></dd></dl>
            <div id="contact-check"></div>
            <div class="contact-actions">
                <button type="button" id="contact-edit">Edit</button>
                <button type="button" class="contact-primary" id="contact-send" disabled>Send message</button>
            </div>
        </div>
        <div id="contact-received" hidden>
            <div id="contact-number">Inquiry number<strong></strong></div>
            <p>Please include this number if you contact us again about the same matter.</p>
            <p id="contact-address"><span></span><strong></strong></p>
            <p>We will review your inquiry and reply by email. Please allow some time for a response.</p>
            <p id="contact-advice"></p>
            <div class="contact-actions">
                <button type="button" class="contact-primary" id="contact-return">Return to previous screen</button>
            </div>
        </div>
        <p role="status" id="contact-status" tabindex="-1"></p>`;
    document.body.append(dialog);
    // The results page closes detail cards on outside clicks and Escape.
    dialog.addEventListener("click", event => event.stopPropagation());
    dialog.addEventListener("keydown", event => {
        if (event.key === "Escape") event.stopPropagation();
    });
    const find = selector => dialog.querySelector(selector);
    const form = find("form");
    const review = find("#contact-review");
    const heading = find("h2");
    const status = find("#contact-status");
    const check = find("#contact-check");
    const edit = find("#contact-edit");
    const send = find("#contact-send");
    const close = find("#contact-close");
    const received = find("#contact-received");
    const number = find("#contact-number");
    const address = find("#contact-address");
    find("#contact-return").onclick = () => dialog.close();
    let widget, fields, token, sending = false;
    let id = crypto.randomUUID();

    function show() {
        if (dialog.open) return;
        dialog.showModal();
        form.elements.topic.focus();
    }
    function open(event) {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        event.stopPropagation();
        show();
    }
    for (const item of [link, guide?.querySelector("a")]) {
        if (!item) continue;
        item.addEventListener("click", open);
        item.setAttribute("aria-haspopup", "dialog");
    }
    if (guide) {
        const fromHash = () => { if (location.hash === "#contact") show(); };
        window.addEventListener("hashchange", fromHash);
        fromHash();
    }
    close.onclick = () => dialog.close();
    dialog.addEventListener("cancel", event => { if (sending) event.preventDefault(); });
    dialog.addEventListener("close", () => {
        if (guide && location.hash === "#contact")
            history.replaceState(history.state, "", location.pathname + location.search);
        startEditing();
    });
    function startEditing() {
        if (widget !== undefined) window.turnstile.remove(widget);
        widget = undefined;
        fields = undefined;
        token = "";
        send.disabled = true;
        status.textContent = "";
        heading.textContent = "Contact";
        received.hidden = true;
        address.querySelector("strong").textContent = "";
        number.querySelector("strong").textContent = "";
        review.hidden = true;
        form.hidden = false;
        if (dialog.open) form.elements.topic.focus();
    }
    edit.onclick = startEditing;
    form.oninput = event => {
        event.target.setCustomValidity("");
        id = crypto.randomUUID();
    };
    form.onsubmit = event => {
        event.preventDefault();
        const data = new FormData(form);
        const values = ["topic", "name", "email", "message"].map(key => data.get(key).trim());
        const [subject, name, email, message] = values;
        const invalid = !name ? "name" : !validEmail(email) ? "email" : !message ? "message" : "";
        if (invalid) {
            const field = form.elements[invalid];
            field.setCustomValidity(invalid === "email" ? "Enter a full email address such as name@example.org." : "Please fill in this field.");
            field.reportValidity();
            return;
        }
        fields = {subject, email, message: "Full name: " + name + "\n\n" + message, website: data.get("website")};
        review.querySelectorAll("dd").forEach((node, i) => { node.textContent = values[i]; });
        heading.textContent = "Review message";
        form.hidden = true;
        review.hidden = false;
        edit.focus({preventScroll:true});
        dialog.scrollTop = 0;
        verify();
    };

    function setToken(value) {
        token = value;
        send.disabled = sending || !token;
    }
    function unavailable() {
        setToken("");
        status.textContent = "Verification is unavailable. Select Edit and review your message again.";
    }
    function render() {
        if (!dialog.open || review.hidden || widget !== undefined) return;
        status.textContent = "";
        widget = window.turnstile.render(check, {
            sitekey: "0x4AAAAAAG4jYQjZZtlHvixo", action: "contact",
            size: check.clientWidth < 310 ? "compact" : "normal",
            callback(value) {
                if (checkNotice(status.textContent)) status.textContent = "";
                setToken(value);
            },
            "expired-callback": () => setToken(""),
            "error-callback": unavailable
        });
    }
    function verify() {
        if (window.turnstile) return render();
        if (check.dataset.loading) return;
        check.dataset.loading = "true";
        status.textContent = "Verification is loading…";
        const timeout = setTimeout(() => {
            if (!window.turnstile) {
                delete check.dataset.loading;
                script.remove();
                if (!review.hidden) unavailable();
            }
        }, 15000);
        const script = document.createElement("script");
        script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
        script.onerror = () => {
            clearTimeout(timeout);
            delete check.dataset.loading;
            if (!review.hidden) unavailable();
        };
        script.onload = () => { clearTimeout(timeout); render(); };
        document.head.append(script);
    }
    send.onclick = async () => {
        if (sending || !token || !fields) return;
        sending = true;
        send.disabled = edit.disabled = close.disabled = true;
        status.textContent = "Sending…";
        try {
            const response = await fetch(endpoint, {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({...fields, token, id}), credentials: "omit",
                referrerPolicy: "no-referrer", redirect: "error", signal: AbortSignal.timeout(45000)
            });
            if (response.status === 202) {
                const receipt = await response.json().catch(() => null);
                const numbered = /^Q-[A-F0-9]{16}$/.test(receipt?.number);
                form.reset();
                id = crypto.randomUUID();
                review.hidden = true;
                review.querySelectorAll("dd").forEach(node => { node.textContent = ""; });
                heading.textContent = "We have received your inquiry";
                status.textContent = "";
                number.hidden = number.nextElementSibling.hidden = !numbered;
                number.querySelector("strong").textContent = numbered ? receipt.number : "";
                address.querySelector("span").textContent = receipt?.sent
                    ? "We sent a confirmation email to" : "Your reply address";
                address.querySelector("strong").textContent = fields.email;
                find("#contact-advice").textContent = receipt?.sent
                    ? "If you do not see the confirmation, check your spam folder and the email address above."
                    : "Your inquiry is saved. Email confirmation could not be verified. You do not need to submit it again.";
                fields = undefined;
                received.hidden = false;
                heading.tabIndex = -1;
                heading.focus({preventScroll:true});
                dialog.scrollTop = 0;
                return;
            }
            status.textContent = sendFailure(response.status);
        } catch {
            status.textContent = "Delivery could not be confirmed. Please check your connection.";
        } finally {
            sending = false;
            edit.disabled = close.disabled = false;
            setToken("");
        }
        window.turnstile.reset(widget);
    };
}
