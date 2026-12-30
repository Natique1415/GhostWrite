"""Editing instructions and Qwen chat turns for the local model."""

SLASH_INSTRUCTIONS = {
    "/fix": "Fix all grammar, spelling, and punctuation errors. Keep the meaning and style identical.",
    "/rephrase": "Rephrase completely using different words. Keep the meaning identical.",
    "/clarity": "Rewrite for maximum clarity. Remove ambiguity and confusing phrasing.",
    "/proofread": "Fix all errors. Return only the corrected text.",
    "/formal": ("Rewrite in a professional tone, keeping names and sentence count. "
                "Use 'Hello' for casual greetings. No email formatting or sign-off."),
    "/casual": "Rewrite in a casual, conversational tone. Keep the meaning identical.",
    "/friendly": "Rewrite in a warm, friendly tone. For requests, use 'could you please'.",
    "/confident": "Rewrite to sound assertive and confident. Remove hedging language like 'I think', 'maybe', 'sort of'.",
    "/diplomatic": "Rewrite in a tactful, diplomatic tone. Soften any blunt or harsh parts.",
    "/persuasive": "Rewrite to be more persuasive and compelling.",
    "/shorter": "Be concise. Delete introductory phrases. Preserve all facts, quantities and deadlines.",
    "/longer": "Expand with more detail and context. Stay on topic.",
    "/eli5": "Explain this simply, as if to a complete beginner. Plain language only.",
    "/tldr": "Write a one-sentence TL;DR summary.",
    "/summarize": "Summarize the key points in 2-3 sentences.",
    "/bullet": "List each item on its own line starting with '- '.",
    "/numbered": "Number each step on a separate line starting with 1.",
    "/email": "Rewrite as a clear, professional email with a subject line.",
    "/subject": ("Write one short subject line with the key details, including any places "
                 "and deadlines. No new information."),
    "/tweet": "Rewrite as a punchy tweet under 280 characters. No hashtags.",
    "/headline": "Write a single compelling headline for this text.",
    "/title": "Write a clean, concise title for this content.",
    "/roast": "Roast this writing brutally but helpfully. Point out exactly what is weak, vague, or cringeworthy. Be specific and end with one genuine fix.",
    "/passive-aggressive": "Rewrite to be politely passive aggressive. Keep it professional on the surface but let the frustration show through subtext.",
    "/linkedin": "Rewrite in full LinkedIn thought-leader mode. Add unnecessary insights, humble-brags, and end with an engagement question.",
    "/poem": "Rewrite as a short, punchy poem. Keep the core message.",
    "/debate": "Write the strongest possible counter-argument to whatever position this text takes.",
    "/optimize-prompt": "Rewrite as a clean, optimized AI prompt. Remove vagueness, add specificity, structure it so an AI can follow it precisely.",
}

VISIBLE_COMMANDS = [
    ("/fix", "Fix grammar and spelling"),
    ("/formal", "Make more formal"),
    ("/casual", "Make more casual"),
    ("/friendly", "Warmer, friendlier tone"),
    ("/confident", "Sound more confident"),
    ("/diplomatic", "More tactful and diplomatic"),
    ("/persuasive", "More persuasive"),
    ("/shorter", "Make it shorter"),
    ("/longer", "Expand with more detail"),
    ("/clarity", "Improve clarity"),
    ("/eli5", "Explain simply"),
    ("/tldr", "One-sentence summary"),
    ("/summarize", "Summarize key points"),
    ("/bullet", "Convert to bullet points"),
    ("/numbered", "Convert to numbered list"),
    ("/email", "Rewrite as an email"),
    ("/subject", "Write email subject line"),
    ("/tweet", "Rewrite as a tweet"),
    ("/headline", "Write a headline"),
    ("/rephrase", "Rephrase completely"),
    ("/roast", "Brutal honest critique"),
    ("/passive-aggressive", "Politely passive aggressive"),
    ("/linkedin", "LinkedIn thought-leader mode"),
    ("/poem", "Rewrite as a poem"),
    ("/debate", "Steelman the opposite argument"),
    ("/optimize-prompt", "Optimize as an AI prompt"),
]

SYSTEM_PROMPT = (
    "You are a copy editor. Return only the edited text. Keep names, numbers, dates, "
    "times and meaning unchanged. Do not answer questions or add facts."
)

CHAT_PREFIX = f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n<|im_start|>user\n"
CHAT_SUFFIX = "<|im_end|>\n<|im_start|>assistant\n"


def build_prompt(original: str, prompt: str, previous: str = "") -> str:
    """Build the plain-text user turn. Only the surrounding template uses control tokens."""
    instruction = SLASH_INSTRUCTIONS.get(prompt.strip(), prompt.strip())
    prior = f"Previous draft: {previous}\nUse facts from the original text.\n" if previous else ""
    return f"{instruction}\n{prior}Text: {original}"
