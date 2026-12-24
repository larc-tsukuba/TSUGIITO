// Deploy as the TSUGIITO contact account. Only the inbox chooses the address.
// The POST has no recipient, subject, body or URL supplied by the form.
function doPost(e) {
  const result = text => ContentService.createTextOutput(text);
  let stage = "input";
  try {
    const raw = e.postData.contents;
    if (raw.length > 100) return result("invalid");
    const ticket = JSON.parse(raw).ticket;
    if (typeof ticket !== "string" || !/^[0-9a-f]{64}$/.test(ticket)) return result("invalid");
    stage = "receipt";
    const reply = UrlFetchApp.fetch("https://tsugiito-contact-dev.akuno.workers.dev/receipt", {
      method: "post", contentType: "application/json", payload: JSON.stringify({ticket}),
      followRedirects: false, muteHttpExceptions: true
    });
    if (reply.getResponseCode() !== 200) return result("invalid");
    const {email, number, cc} = JSON.parse(reply.getContentText());
    if (!/^Q-[0-9A-F]{16}$/.test(number) ||
        !/^[A-Za-z0-9.!#$%&'*+/=?^_{}|~-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,}$/.test(email)) {
      return result("invalid");
    }
    const message = {
      to: email,
      name: "TSUGIITO",
      subject: "[TSUGIITO] We have received your inquiry (" + number + ")",
      body: [
        "Thank you for contacting TSUGIITO.",
        "",
        "Inquiry number: " + number,
        "",
        "Please include this number if you contact us again about the same matter.",
        "We will review your inquiry and reply by email. Please allow some time for a response.",
        "",
        "For your privacy, this confirmation does not include the contents of your inquiry.",
        "If you did not submit an inquiry, you can ignore this email.",
        "",
        "TSUGIITO"
      ].join("\n")
    };
    if (typeof cc === "string" && /^[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(cc) &&
        cc.toLowerCase() !== email.toLowerCase()) message.cc = cc;
    stage = "mail";
    MailApp.sendEmail(message);
    return result("sent");
  } catch (_) {
    console.warn("Confirmation failed at " + stage);
    return result("unconfirmed");
  }
}
