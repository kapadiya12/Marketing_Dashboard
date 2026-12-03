"""Adds two more ShiftEaze Reddit answers (evening-shift thread, r/Firefighting) from the posted screenshots.

Only touches the ShiftEaze product, and only when it exists. Safe to run twice.
"""
from django.db import migrations

EVENING_ANSWER = (
    "Been around shift work a lot, so a few things that actually help:\n\n"
    "1. Find out the real overlap. EU clients usually need 3–4 hours of overlap (roughly 1:30–5:30 PM IST covers "
    "CET mornings and afternoons). Ask your lead in writing what the client actually needs. A lot of teams end up "
    "at 12:30–8:30 or similar once someone pushes on it.\n"
    "2. Protect one or two evenings a week. Agree with your team that calls after 7 PM on those days need a real "
    "reason. Even two predictable evenings make your life feel like yours again.\n"
    "3. Move your \"evening life\" to the morning. Gym, errands, breakfast or a walk with your spouse, "
    "appointments. Mornings feel wasted at first because you're still running on the old routine, but once you "
    "plan them, they become your free time.\n"
    "4. Eat on a fixed schedule. Lunch at 2 and nothing until 10 PM wrecks your energy (and your stomach, like "
    "someone said above). Have a proper meal around 5–6 PM.\n"
    "5. Set a review date. If it's still this bad after 2–3 months, raise it formally. A 10-year-experience "
    "person has leverage to ask for a different project or timing.\n\n"
    "11:30–9:30 hits hardest in the first few months. It does get better once your routine is planned around it "
    "rather than squeezed into what's left.\n\n"
    "(Disclosure: I work on ShiftEaze (https://shifteaze.io), a shift-management platform for large frontline "
    "teams. Most of the above comes from seeing what predictable shifts do for people's lives versus what chaotic "
    "ones do.)"
)

FIREFIGHTING_ANSWER = (
    "That OT list system is really well thought out, especially weighting by total OT worked and not just \"last "
    "person moves to the top.\" That's what keeps it from feeling rigged.\n\n"
    "We use the same logic in 24/7 port operations (thousands of operators across multiple terminals). Open "
    "shifts get offered down a fair-rotation list automatically, and every yes/no is logged. Two things it fixed "
    "for us: complaints that \"the same guy always gets OT\" stopped, because anyone could see who was offered "
    "what, and mandatory holdovers dropped because the open shift got filled hours earlier instead of at shift "
    "change.\n\n"
    "Disclosure: I work on ShiftEaze (https://shifteaze.io), the platform we built for this. Not pitching it to "
    "fire departments, since your CBAs and platoon rules are their own world, but the fair-rotation OT list idea "
    "works anywhere."
)

POSTS = [
    ("Reddit (evening shift thread)", "Adjusting to a late evening shift while working with EU clients",
     EVENING_ANSWER),
    ("r/Firefighting", "Fair overtime (OT) list systems", FIREFIGHTING_ANSWER),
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
        ("community_marketing", "0004_shifteaze_reddit_posts"),
    ]

    operations = [migrations.RunPython(add_posts, remove_posts)]
