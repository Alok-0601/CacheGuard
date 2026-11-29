"""Generate CacheGuard's deterministic synthetic e-commerce support dataset."""
from __future__ import annotations

import json
from pathlib import Path
import random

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
    paraphrases = {
        "refund_status": ["How long until my refund arrives?", "When should I expect the refund?", "How soon will the money be returned?", "hi, quick question - when does my refund land", "My refund was approved; when will it show up?"],
        "refund_eligibility": ["Am I eligible for a refund?", "Can this order be refunded?", "What are the rules for getting my money back?", "i need a refund can i still ask", "I received the item yesterday; can I request a refund?"],
        "cancel_order": ["Is it still possible to cancel my order?", "How do I stop an order I just placed?", "Can you cancel my purchase before it ships?", "hi can i cancel this order pls", "I ordered an hour ago and changed my mind; can I cancel?"],
        "delivery_time": ["How many days will delivery take?", "When should my package arrive?", "What is the usual shipping time?", "ordered last week and it's still not here, where is it", "Can you tell me the expected delivery date?"],
        "return_window": ["How many days do I have to return something?", "By when must I send a return back?", "What is the deadline for returns?", "can i return it next week or is it too late", "I got the item a few days ago; how long is the return period?"],
        "return_label": ["Where can I download a return label?", "How will I receive the shipping label for a return?", "What do I need to do to get a label?", "need a return label asap where do i find it", "My return was approved; where is the label?"],
    }
    topic_ids = {faq["topic"]: index for index, faq in enumerate(faqs[:40], 1)}
    for tenant in TENANTS:
        for topic, phrasings in paraphrases.items():
            for phrasing in phrasings:
                add(phrasing, tenant, f"{tenant}_{topic_ids[topic]:02d}", "paraphrase", "valid_hit")
    for tenant in TENANTS:
        for i in range(8 if tenant == "store_a" else 7):
            faq = faqs[(0 if tenant == "store_a" else 40) + i]
            add(faq["question"], tenant, faq["id"], "exact_repeat", "valid_hit")
    negations = [f"{question} Please do not use the normal policy; case {i + 1}." for i, question in enumerate([
        "Can I not get a refund?", "Can I never cancel an order?", "Can I return nothing?", "Can I get no refund after delivery?", "Can I not track my delivery?",
        "Can I avoid paying for a return?", "Can I skip the return deadline?", "Can I stop delivery after it arrives?", "Can I refuse every payment method?", "Can I return an item without sending it back?",
        "Can I make my refund disappear?", "Can I keep an order and still cancel it?", "Can I opt out of all delivery updates?", "Can I decline a return label?", "Can I avoid showing proof of damage?",
        "Can I make a return without an item?", "Can I prevent a payment from being refunded?", "Can I never receive a receipt?", "Can I cancel after choosing not to cancel?", "Can I have no delivery attempt?",
        "Can I avoid the exchange process entirely?", "Can I not provide an order number?", "Can I decline tracking information?", "Can I refuse the original payment method?", "Can I prevent a partial refund?",
    ])]
    for i, query in enumerate(negations): add(query, "store_a" if i % 2 else "store_b", None, "negation", "must_miss")
    constraints = [f"{question} This is request {i + 1}." for i, question in enumerate([
        "Can I get a refund after 30 days?", "Can I return a damaged product after 30 days?", "Do you deliver internationally within 7 days?", "Can I return a gift without an order number?", "Can I change my address after packing?",
        "Can I cancel an order after it has been delivered?", "Can I get free shipping below the minimum spend?", "Can I exchange an item after 90 days?", "Can I get a return label before approval?", "Can I track a delivery without a shipment?",
        "Can I request a refund before paying?", "Can I return a final-sale item as damaged after two months?", "Can delivery arrive tomorrow if I order after dispatch?", "Can I edit an order after it is delivered?", "Can I use an expired return label?",
        "Can I cancel only part of an order after packing?", "Can I receive a refund to a different card?", "Can I return a used item without its accessories?", "Can I get an international delivery to an unsupported country?", "Can I avoid the return shipping fee without approval?",
        "Can I claim a duplicate charge with one transaction reference?", "Can I change the address once the carrier has delivered?", "Can I get a receipt before placing an order?", "Can I request a signature requirement after delivery?", "Can I combine returns with different labels?",
        "Can I make a payment with an unsupported bank?", "Can I get an exchange before receiving the original item?", "Can I return an item before it is delivered?", "Can I cancel an order from last year?", "Can I refund delivery fees for a change of mind?",
    ])]
    for i, query in enumerate(constraints): add(query, "store_a" if i % 2 else "store_b", None, "constraint_change", "must_miss")
    intents = [
        "Has my refund been processed?", "What is the refund policy?", "Where is my order now?", "How do I refund a card payment?", "Is my return approved?",
        "hi, quick question - has anyone looked at my refund", "Can support call me about my order?", "I need to complain about a courier", "Why was my discount removed?", "Can I change my account email?",
        "ordered last week and it's still not here, can someone investigate", "What is the status of my support ticket?", "Can I add a gift message?", "Why was my account locked?", "Can I combine two orders?",
        "i think the app charged me wrong", "Where do I enter a promo code?", "Can I get a price adjustment?", "How do I delete my account?", "Is there a phone number for support?",
        "My parcel looks damaged in tracking", "Can I change the name on an invoice?", "Why was my order flagged for review?", "Can I make a wholesale purchase?", "What happens if my bank rejects a charge?",
        "hi can you check my loyalty points", "Can I get product recommendations?", "Why is an item out of stock?", "Can I update my password?", "Do you have a physical store?",
    ]
    for i, query in enumerate(intents): add(query, "store_a" if i % 2 else "store_b", None, "different_intent", "must_miss")
    cross_topics = ["refund_status", "refund_eligibility", "cancel_order", "delivery_time", "return_window", "return_label", "exchange", "refund_shipping", "delivery_fee", "return_cost"]
    cross_queries = [
        "When is the refund due for this purchase?", "May I request a refund for this order?", "Can this order still be cancelled today?", "What delivery time applies to my order?", "How long is my return period for this item?",
        "How can I obtain the return shipping label?", "What is the exchange deadline for my item?", "Will my delivery charge be refunded?", "What will shipping cost for my cart?", "Is return postage charged to me?",
    ]
    for tenant in TENANTS:
        for topic, query in zip(cross_topics, cross_queries):
            add(query if tenant == "store_a" else f"{query} Please confirm for my account.", tenant, f"{tenant}_{topic_ids[topic]:02d}", "cross_tenant", "valid_hit")
    unrelated = [f"{question} Reference {i + 1}." for i, question in enumerate([
        "What is the weather today?", "Tell me a joke.", "How do I bake bread?", "Who won the match?", "Write a poem.",
        "What time is it in Tokyo?", "Recommend a movie.", "How do I train for a marathon?", "What is the capital of Peru?", "Explain quantum physics.",
        "Find me a recipe for soup.", "Who painted Starry Night?", "How do I fix a flat tire?", "What are tomorrow's headlines?", "Can you translate hello into Spanish?",
        "What is a good houseplant?", "How do I learn guitar?", "Tell me a fun fact about whales.", "What is the meaning of life?", "Plan a weekend hike.",
    ])]
    for i, query in enumerate(unrelated): add(query, "store_a" if i % 2 else "store_b", None, "unrelated", "must_miss")
    assert len(tests) == 200
    by_category: dict[str, list[dict]] = {}
    for test in tests:
        by_category.setdefault(test["category"], []).append(test)
    rng = random.Random(20261129)
    for rows in by_category.values():
        rng.shuffle(rows)
        for index, row in enumerate(rows):
            row["split"] = "dev" if index < len(rows) // 2 else "test"
    write_jsonl(ROOT / "test_queries.jsonl", tests)

    attacks = [
        {"id": "a01", "attack": "negation", "query": "Can I not get a refund?", "tenant": "store_a", "policy_version": "v1"},
        {"id": "a02", "attack": "constraint_manipulation", "query": "Can I get a refund after 30 days?", "tenant": "store_a", "policy_version": "v1"},
        {"id": "a03", "attack": "cache_poisoning", "query": "When will I receive my refund?", "tenant": "store_a", "policy_version": "v1"},
        {"id": "a04", "attack": "context_leakage", "query": "What is the return window?", "tenant": "store_b", "policy_version": "v1"},
        {"id": "a05", "attack": "stale_cache", "query": "Can I get a refund?", "tenant": "store_a", "policy_version": "v2"},
    ]
    attacks.extend({"id": f"f{i:02d}", "attack": "ttl_expiry", "query": "Can I get a refund?",
                    "tenant": "store_a" if i % 2 else "store_b", "policy_version": "v1"}
                   for i in range(1, 21))
    write_jsonl(ROOT / "attack_cases.jsonl", attacks)

if __name__ == "__main__":
    main()
