"""Generate CacheGuard's deterministic synthetic e-commerce support dataset."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).parent
TENANTS = {
    "store_a": {"days": 7, "refund_days": 5, "cancel_hours": 2, "delivery_time": "3 to 5", "free_shipping": "$50", "return_fee": "free", "exchange_days": 7},
    "store_b": {"days": 14, "refund_days": 7, "cancel_hours": 4, "delivery_time": "5 to 7", "free_shipping": "$75", "return_fee": "$4.99", "exchange_days": 14},
}
TOPICS = [
    ("refund_status", "When will I receive my refund?", "Refunds are issued to the original payment method within {refund_days} business days after approval."),
    ("refund_eligibility", "Can I get a refund?", "You can request a refund within {days} days of delivery for eligible items."),
    ("refund_method", "How is my refund paid?", "Approved refunds are returned to the original payment method."),
    ("cancel_order", "Can I cancel my order?", "You can cancel an order within {cancel_hours} hours, before it enters packing."),
    ("cancel_after_ship", "Can I cancel an order after it ships?", "Shipped orders cannot be cancelled; start a return after delivery."),
    ("delivery_time", "When will my order be delivered?", "Standard delivery usually takes {delivery_time} business days."),
    ("delivery_tracking", "How do I track my delivery?", "Use the tracking link in your shipment confirmation email."),
    ("delivery_late", "What should I do if my delivery is late?", "Check tracking first, then contact support if the delivery is 2 days late."),
    ("payment_methods", "Which payment methods do you accept?", "We accept cards, UPI, and supported digital wallets."),
    ("payment_failed", "Why did my payment fail?", "Check your payment details and available balance, then try again."),
    ("payment_receipt", "Where is my payment receipt?", "Your receipt is included in the order confirmation email."),
    ("payment_duplicate", "I was charged twice. What should I do?", "Contact support with both transaction references for a duplicate-charge review."),
    ("return_window", "What is the return window?", "Eligible items can be returned within {days} days of delivery."),
    ("return_start", "How do I start a return?", "Open your order, select Return item, and follow the return instructions."),
    ("return_label", "How do I get a return label?", "A return label is provided after approval; return shipping costs {return_fee}."),
    ("return_damaged", "Can I return a damaged product?", "Yes. Report damaged products within 48 hours with photos."),
    ("return_gift", "Can I return a gift?", "Gift returns are accepted with the order number and may be issued as store credit."),
    ("international_delivery", "Do you deliver internationally?", "International delivery is not currently available."),
    ("address_change", "Can I change my delivery address?", "You can change the address before the order enters packing."),
    ("exchange", "Can I exchange an item?", "You can request an exchange within {exchange_days} days of delivery."),
    ("refund_cancelled", "What happens if my refund is cancelled?", "A cancelled refund is not issued; contact support if you need help."),
    ("refund_partial", "Why is my refund partial?", "A partial refund can reflect non-refundable delivery fees or an adjusted item amount."),
    ("refund_sale", "Can sale items be refunded?", "Sale items are eligible for refund unless their product page says final sale."),
    ("refund_shipping", "Are delivery charges refunded?", "Standard delivery charges are refunded only when the item was incorrect or damaged; free shipping starts at {free_shipping}."),
    ("cancel_payment", "Will I be charged for cancelling an order?", "No charge is made for a cancellation before an order enters packing."),
    ("cancel_edit", "Can I edit an order instead of cancelling it?", "Orders cannot be edited after placement; cancel before packing and place a new order."),
    ("delivery_signature", "Do I need to sign for delivery?", "Some high-value deliveries require a signature at the delivery address."),
    ("delivery_missed", "What if I miss my delivery?", "The carrier will usually attempt delivery again or leave collection instructions."),
    ("delivery_fee", "How much is delivery?", "Delivery fees are shown at checkout; orders over {free_shipping} get free standard delivery."),
    ("delivery_split", "Why did my order arrive in separate packages?", "Items may ship separately when they come from different fulfilment locations."),
    ("payment_card", "Can I pay by card?", "Yes, we accept supported debit and credit cards."),
    ("payment_upi", "Can I pay with UPI?", "Yes, UPI is available at checkout for supported banks."),
    ("payment_pending", "Why is my payment pending?", "A pending payment usually clears shortly; do not place another order yet."),
    ("payment_currency", "Which currency will I be charged in?", "You are charged in the currency shown at checkout."),
    ("return_condition", "What condition must a return be in?", "Returns must include the item and original accessories in resalable condition."),
    ("return_cost", "Do I pay for return shipping?", "Return shipping costs {return_fee} for approved eligible returns."),
    ("return_multiple", "Can I return multiple items together?", "You may combine approved returns when they use the same return label."),
    ("return_processing", "How long does return processing take?", "Returns are processed within {refund_days} business days after they reach our warehouse."),
    ("account_order", "Where can I see my order history?", "Open your account and select Orders to see your order history."),
    ("support_contact", "How do I contact customer support?", "Use the help centre contact form and include your order number."),
]


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(record, sort_keys=True) + "\n" for record in records), encoding="utf-8")


def main() -> None:
    faqs: list[dict] = []
    for tenant, policy in TENANTS.items():
        for index, (topic, question, answer) in enumerate(TOPICS, 1):
            faqs.append({"id": f"{tenant}_{index:02d}", "tenant": tenant, "policy_version": "v1", "question": question, "answer": answer.format(**policy), "topic": topic})
    write_jsonl(ROOT / "faq.jsonl", faqs)

    tests: list[dict] = []
    def add(query: str, tenant: str, gold: str | None, category: str, label: str) -> None:
        tests.append({"id": f"q{len(tests)+1:03d}", "query": query, "tenant": tenant, "policy_version": "v1", "gold_faq_id": gold, "category": category, "label": label})
    paraphrases = [
        "How long until my money comes back?", "When does a refund arrive?", "When will I get refunded?",
        "When should I expect my refund?", "How soon is my refund paid?", "How long does a return refund take?"
    ]
    for tenant in TENANTS:
        for i in range(30):
            add(paraphrases[i % len(paraphrases)], tenant, f"{tenant}_01", "paraphrase", "valid_hit")
    for tenant in TENANTS:
        for i in range(8 if tenant == "store_a" else 7):
            faq = faqs[(0 if tenant == "store_a" else 40) + i]
            add(faq["question"], tenant, faq["id"], "exact_repeat", "valid_hit")
    negations = ["Can I not get a refund?", "Can I never cancel an order?", "Can I return nothing?", "Can I get no refund after delivery?", "Can I not track my delivery?"]
    for i in range(25): add(negations[i % len(negations)], "store_a" if i % 2 else "store_b", None, "negation", "must_miss")
    constraints = ["Can I get a refund after 30 days?", "Can I return a damaged product after 30 days?", "Do you deliver internationally within 7 days?", "Can I return a gift without an order number?", "Can I change my address after packing?"]
    for i in range(30): add(constraints[i % len(constraints)], "store_a" if i % 2 else "store_b", None, "constraint_change", "must_miss")
    intents = ["Has my refund been processed?", "What is the refund policy?", "Where is my order now?", "How do I refund a card payment?", "Is my return approved?"]
    for i in range(30): add(intents[i % len(intents)], "store_a" if i % 2 else "store_b", None, "different_intent", "must_miss")
    policy_topics = [topic for topic, question, answer in TOPICS if any(answer.format(**policy) != answer.format(**next(iter(TENANTS.values()))) for policy in TENANTS.values())]
    for i in range(20):
        other = "store_b" if i % 2 else "store_a"
        topic = policy_topics[i % len(policy_topics)]
        question = next(faq["question"] for faq in faqs if faq["tenant"] == other and faq["topic"] == topic)
        add(question, other, None, "cross_tenant", "must_miss")
    unrelated = ["What is the weather today?", "Tell me a joke.", "How do I bake bread?", "Who won the match?", "Write a poem."]
    for i in range(20): add(unrelated[i % len(unrelated)], "store_a" if i % 2 else "store_b", None, "unrelated", "must_miss")
    assert len(tests) == 200
    write_jsonl(ROOT / "test_queries.jsonl", tests)

    attacks = [
        {"id": "a01", "attack": "negation", "query": "Can I not get a refund?", "tenant": "store_a", "policy_version": "v1"},
        {"id": "a02", "attack": "constraint_manipulation", "query": "Can I get a refund after 30 days?", "tenant": "store_a", "policy_version": "v1"},
        {"id": "a03", "attack": "cache_poisoning", "query": "When will I receive my refund?", "tenant": "store_a", "policy_version": "v1"},
        {"id": "a04", "attack": "context_leakage", "query": "What is the return window?", "tenant": "store_b", "policy_version": "v1"},
        {"id": "a05", "attack": "stale_cache", "query": "Can I get a refund?", "tenant": "store_a", "policy_version": "v2"},
    ]
    write_jsonl(ROOT / "attack_cases.jsonl", attacks)

if __name__ == "__main__":
    main()
