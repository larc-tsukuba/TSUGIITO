// The mailer can redeem a one-use ticket for a single validated recipient.
// No free text, sender name, reply address or mail credential goes into this POST.
export function mailEnabled(env) {
    return /^https:\/\/script\.google\.com\/macros\/s\/[A-Za-z0-9_-]+\/exec$/.test(env.RECEIPT_URL || "");
}

export async function sendConfirmation(env, ticket) {
    if (!ticket || !mailEnabled(env)) return false;
    try {
        const signal=AbortSignal.timeout(18000);
        let res=await fetch(env.RECEIPT_URL, {
            method:"POST", body:JSON.stringify({ticket}), headers:{"Content-Type":"application/json"},
            redirect:"manual", signal
        });
        // Apps Script ContentService serves its response from a one-time download URL.
        if (res.status===302 || res.status===303) {
            const next=new URL(res.headers.get("Location"));
            if (next.origin!=="https://script.googleusercontent.com") return false;
            // Use manual mode on both requests. This Worker rejects redirect: "error".
            res=await fetch(next,{redirect:"manual",signal});
        }
        return res.ok && (await res.text()).trim()==="sent";
    } catch {
        return false;
    }
}
