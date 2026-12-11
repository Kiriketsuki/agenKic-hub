const webhookUrl = process.env.BOT_HOOK_URL || process.env.BOSSI_HOOK_URL;
const timeoutMs = 3000;
const kinds = ['done', 'question', 'requested_ping'];

async function main(args) {
  const dryRun = args.at(-1) === '--dry-run';
  const fields = dryRun ? args.slice(0, -1) : args;
  const secret = process.env.BOT_HOOK_SECRET || process.env.BOSSI_HOOK_SECRET;
  if (!dryRun && (!webhookUrl || !secret)) {
    const missing = [];
    if (!webhookUrl) missing.push('BOT_HOOK_URL (or BOSSI_HOOK_URL)');
    if (!secret) missing.push('BOT_HOOK_SECRET (or BOSSI_HOOK_SECRET)');
    console.log(`${missing.join(' and ')} not set`);
    return;
  }

  const [kind, title, threadId, environmentId, summary] = fields;
  if (fields.length !== 5 || !kinds.includes(kind) ||
      fields.some((value) => !value.trim())) {
    console.error(`Usage: node bossi-hook.mjs <${kinds.join('|')}> <title> <threadId> <environmentId> <summary> [--dry-run]`);
    process.exitCode = 2;
    return;
  }

  const body = JSON.stringify({ kind, title, threadId, environmentId, summary });
  if (dryRun) {
    console.log(body);
    return;
  }

  let failure = 'unknown error';
  for (let attempt = 0; attempt < 2; attempt++) {
    let response;
    try {
      response = await fetch(webhookUrl, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${secret}`,
          'Content-Type': 'application/json',
        },
        body,
        redirect: 'manual',
        signal: AbortSignal.timeout(timeoutMs),
      });
    } catch (error) {
      const name = error?.name || 'Error';
      const code = error?.cause?.code ?? error?.code;
      failure = code ? `${name} (${code})` : name;
      const transient = error?.name === 'TimeoutError' || error?.cause?.code?.startsWith('E') ||
        ['UND_ERR_CONNECT_TIMEOUT', 'UND_ERR_SOCKET'].includes(error?.cause?.code);
      if (transient && attempt === 0) continue;
      break;
    }

    await response.body?.cancel().catch(() => {});
    if (response.ok) return;
    failure = `HTTP ${response.status}`;
    if (response.status !== 408 && response.status !== 429 && response.status < 500) break;
  }

  throw new Error(`Bot webhook delivery failed: ${failure}`);
}

await main(process.argv.slice(2));
