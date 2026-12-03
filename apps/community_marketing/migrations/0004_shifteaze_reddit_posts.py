"""Adds ShiftEaze's Reddit answers (from the posted screenshots) to the Reddit, Quora & Q&A module.

Only touches the ShiftEaze product, and only when it exists. Safe to run twice: a post is skipped if a record with
the same question and subreddit is already there.
"""
from django.db import migrations

LONG_ANSWER = (
    "Seen this a lot at scale. I work on rostering for 6,000+ operators across multiple port terminals running "
    "24/7, and almost every \"unfair schedule\" fight I've seen came from the same root cause: one person had "
    "manual control and nobody could see how decisions were made. Obvious_Muffin9366's story is the textbook "
    "case.\n\n"
    "What actually fixed it for us:\n"
    "1. Fixed rotation patterns instead of hand-built weeks. Everyone rotates on the same cycle (e.g. 2 days, "
    "2 nights, 2 off) from their own start date. The roster is generated from the pattern, so nobody can quietly "
    "give themselves 6 evening shifts in a row.\n"
    "2. Changes leave a trail. Swaps and leave go through a request and an approval, not a direct edit. When "
    "someone says \"the scheduler is playing favorites,\" you can actually check instead of arguing.\n"
    "3. Overtime offered in a set order, with a record. This solves Amesali's situation. Open shifts are offered "
    "down a defined list and every yes/no is logged. When someone complains that one guy gets all the OT, you can "
    "show them they were offered it 6 times and said no 6 times. Complaint over.\n"
    "4. \"Make it suck equally,\" like FoxtrotSierraTango said. Rebalance nights and weekends on a schedule, and "
    "make the balance visible to the team.\n\n"
    "Disclosure: I'm the PM on ShiftEaze (https://shifteaze.io), the platform we built around this: "
    "auto-rostering on rotation patterns, approval-based swaps and leave, and automated calling to offer open "
    "shifts and overtime in order. Happy to share how we set up the rules if anyone's dealing with large shift "
    "teams."
)

SHORT_ANSWER = (
    "I'm the PM on ShiftEaze (https://shifteaze.io), the platform we built to do the above: auto-rostering for "
    "rotating cycles, swap/leave approvals, attendance dashboards, and automated confirmation calls in local "
    "languages. At the port, shift manpower fulfillment went from about 84% to 94.5%. Happy to share more if "
    "anyone's dealing with large shift-based teams."
)

POSTS = [
    ("r/managers", "Unfair shift scheduling and overtime between employees", LONG_ANSWER),
    ("r/BPOinPH", "Unfair shift scheduling and overtime between employees", LONG_ANSWER),
    ("Reddit (shift scheduling thread)", "Shift swaps and scheduling software for shift teams", SHORT_ANSWER),
]


def add_posts(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    CommunityPost = apps.get_model("community_marketing", "CommunityPost")
    product = Product.objects.filter(slug="shifteaze").first()
    if product is None:
        return
    for community, topic, answer in POSTS:
        if CommunityPost.objects.filter(product=product, community=community, topic=topic).exists():
            continue
        CommunityPost.objects.create(
            product=product, platform="reddit", community=community, topic=topic, answer_summary=answer,
            status="published", content_approval="not_required", upvotes=1, comments_count=0,
        )


def remove_posts(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    CommunityPost = apps.get_model("community_marketing", "CommunityPost")
    product = Product.objects.filter(slug="shifteaze").first()
    if product is None:
        return
    for community, topic, answer in POSTS:
        CommunityPost.objects.filter(product=product, community=community, topic=topic,
                                     answer_summary=answer).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("community_marketing", "0003_alter_communitypost_answer_summary_and_more"),
        ("products", "0001_initial"),
    ]

    operations = [migrations.RunPython(add_posts, remove_posts)]
