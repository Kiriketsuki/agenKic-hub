# Decision model providers

Verified specifications for the two built-in decision model providers as of December 2026.

## Google Gemini Decision 1

- **Model ID:** `gemini-decision-1` (launched November 11, 2026).
- **Endpoint:** `POST https://generativelanguage.googleapis.com/v1beta/decisions` with header `x-goog-api-key`.
- **SDK:** `google-genai` 3.2+ (`client.decisions.create`) or `@google/genai` latest (`ai.decisions.create`), both with `apiVersion: "v1beta"`.
- **Primitives:** `noul` (0.01 to 0.99 plus confidence), `choice` (2 to 255 options), `score` (2 to 255 levels, 2 to 10 recommended).
- **Input limits:** 262,144 tokens across shared input and all questions, up to 1,000 questions per request.
- **Modalities:** Text, images, audio, video (Files API, YouTube URL, HTTPS URL, or base64), and PDFs (up to 50 MB inline).
- **Output tokens:** Literally `0` (`total_output_tokens: 0`).
- **Unsupported features:** Text generation, thinking, structured outputs, function calling, context caching, Batch API, Flex or Priority inference, `gs://` URIs, and media inside question instructions.
- **Pricing:** Free Tier at USD 0 (200 RPM, 50,000 TPM, 10,000 RPD). Paid Tier at USD 0.10 per 1M input tokens (Tier 1: 4,500 RPM, 3M TPM, 150K RPD).
- **Consumer subscription note:** The Gemini chat app does not expose `gemini-decision-1`. Google AI Ultra plans include monthly Cloud credits in Google AI Studio (USD 40 on Ultra 5x, USD 100 on Ultra 20x). Those credits pay for Paid Tier API usage once Cloud Billing activates.
- **Privacy:** Google may use Free Tier inputs to improve products. Paid Tier traffic stays excluded from product training.
- **Official sources:**
  - `https://aistudio.google.com/docs/models/gemini-decision-1`
  - `https://aistudio.google.com/docs/decisions-api`
  - `https://aistudio.google.com/docs/pricing`
  - `https://aistudio.google.com/docs/rate-limits`

## TypeSafe AI Jev

- **Model IDs:** `jev-latest` (alias for `jev-1.14.0`, released October 14, 2026), `jev-1.13.0`.
- **Endpoint:** `POST https://api.typesafe.ai/v1/systemone` with header `Authorization: Bearer $TYPESAFE_API_KEY`.
- **SDKs:** `typesafe-sdk` (Python 3.10+) and `@typesafe-ai/sdk` (Node.js 22+).
- **Primitives:** `noul`, `choice`, `score`, and `box` (bounding boxes in Jev 1.14).
- **Context limits:** 64K tokens per request and 32K tokens per question by default. Pass header `TypeSafe-Danger-Zone-Long-Context: true` to raise both to 262K tokens.
- **Modalities:** Text (strings, JSON objects, arrays) and PNG or JPEG images anywhere in the request. Jev does not accept audio, video, or native PDFs.
- **Output tokens:** Output tokens cost USD 0, though raw `usage.output_tokens` reports a small positive count.
- **Pricing and access:** USD 0.042 per 1M input tokens on pay-as-you-go prepaid balance. TypeSafe ended its initial USD 5 welcome credit on September 27, 2026, so new accounts have no ongoing free tier.
- **Privacy:** TypeSafe does not train Jev on customer requests or responses. Enterprise plans add zero data retention and BAA options.
- **Official sources:**
  - `https://docs.typesafe.ai/introduction/quickstart`
  - `https://docs.typesafe.ai/models`
  - `https://docs.typesafe.ai/model-jaggedness`
  - `https://typesafe.ai/pricing`

## Choosing between them

- Pick **`gemini-decision-1`** for zero-spend prototyping on public data, native PDF, audio, or video inputs, or up to 1,000 parallel questions in one pass.
- Pick **`jev-latest`** for lower paid input pricing (USD 0.042 vs USD 0.10 per 1M tokens), bounding boxes (`box`), or images inside question criteria.
- Use **`tools/deKide`** (`dekide`) to write one question spec and switch providers with `--provider gemini` or `--provider typesafe`.
