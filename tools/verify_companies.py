"""Probe candidate job boards and write config/companies.yaml with only the
slugs that actually return data. Run: python tools/verify_companies.py

Add a candidate to CANDIDATES below, rerun, and it is kept only if it responds.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml

from radar.config import CONFIG_DIR
from radar.http import Client
from radar.sources.boards import fetch_board
from radar.sources.common import looks_like_internship

# (provider, slug, display name, category, website)
CANDIDATES: list[tuple[str, str, str, str, str]] = [
    # ---------- robotics, hardware, aerospace, automation ----------
    ("greenhouse", "waymo", "Waymo", "robotics", "https://waymo.com"),
    ("greenhouse", "nuro", "Nuro", "robotics", "https://nuro.ai"),
    ("greenhouse", "aurora", "Aurora Innovation", "robotics", "https://aurora.tech"),
    ("greenhouse", "skydio", "Skydio", "robotics", "https://skydio.com"),
    ("greenhouse", "zipline", "Zipline", "robotics", "https://flyzipline.com"),
    ("greenhouse", "ziplineinternational", "Zipline", "robotics", "https://flyzipline.com"),
    ("greenhouse", "bostondynamics", "Boston Dynamics", "robotics", "https://bostondynamics.com"),
    ("greenhouse", "agilityrobotics", "Agility Robotics", "robotics", "https://agilityrobotics.com"),
    ("greenhouse", "apptronik", "Apptronik", "robotics", "https://apptronik.com"),
    ("greenhouse", "figureai", "Figure", "robotics", "https://figure.ai"),
    ("greenhouse", "1x", "1X Technologies", "robotics", "https://1x.tech"),
    ("greenhouse", "pathrobotics", "Path Robotics", "robotics", "https://path-robotics.com"),
    ("greenhouse", "machinalabs", "Machina Labs", "robotics", "https://machinalabs.ai"),
    ("greenhouse", "brightmachines", "Bright Machines", "robotics", "https://brightmachines.com"),
    ("greenhouse", "formlabs", "Formlabs", "robotics", "https://formlabs.com"),
    ("greenhouse", "markforged", "Markforged", "robotics", "https://markforged.com"),
    ("greenhouse", "velo3d", "Velo3D", "robotics", "https://velo3d.com"),
    ("greenhouse", "carbon", "Carbon", "robotics", "https://carbon3d.com"),
    ("greenhouse", "desktopmetal", "Desktop Metal", "robotics", "https://desktopmetal.com"),
    ("greenhouse", "ouster", "Ouster", "robotics", "https://ouster.com"),
    ("greenhouse", "luminartech", "Luminar", "robotics", "https://luminartech.com"),
    ("greenhouse", "aeva", "Aeva", "robotics", "https://aeva.com"),
    ("greenhouse", "andurilindustries", "Anduril Industries", "robotics", "https://anduril.com"),
    ("greenhouse", "anduril", "Anduril Industries", "robotics", "https://anduril.com"),
    ("greenhouse", "shieldai", "Shield AI", "robotics", "https://shield.ai"),
    ("greenhouse", "saronic", "Saronic", "robotics", "https://saronic.com"),
    ("greenhouse", "appliedintuition", "Applied Intuition", "robotics", "https://appliedintuition.com"),
    ("greenhouse", "relativityspace", "Relativity Space", "robotics", "https://relativityspace.com"),
    ("greenhouse", "astranis", "Astranis", "robotics", "https://astranis.com"),
    ("greenhouse", "varda", "Varda Space", "robotics", "https://varda.com"),
    ("greenhouse", "fireflyaerospace", "Firefly Aerospace", "robotics", "https://fireflyspace.com"),
    ("greenhouse", "stokespace", "Stoke Space", "robotics", "https://stokespace.com"),
    ("greenhouse", "ursamajor", "Ursa Major", "robotics", "https://ursamajor.com"),
    ("greenhouse", "hermeus", "Hermeus", "robotics", "https://hermeus.com"),
    ("greenhouse", "boomsupersonic", "Boom Supersonic", "robotics", "https://boomsupersonic.com"),
    ("greenhouse", "jobyaviation", "Joby Aviation", "robotics", "https://jobyaviation.com"),
    ("greenhouse", "archeraviation", "Archer Aviation", "robotics", "https://archer.com"),
    ("greenhouse", "rivian", "Rivian", "robotics", "https://rivian.com"),
    ("greenhouse", "lucidmotors", "Lucid Motors", "robotics", "https://lucidmotors.com"),
    ("greenhouse", "nvidia", "NVIDIA", "robotics", "https://nvidia.com"),
    ("greenhouse", "cruise", "Cruise", "robotics", "https://getcruise.com"),
    ("greenhouse", "iRobot", "iRobot", "robotics", "https://irobot.com"),
    ("greenhouse", "vicarious", "Vicarious", "robotics", ""),
    ("lever", "dexterity", "Dexterity", "robotics", "https://dexterity.ai"),
    ("lever", "matician", "Matic", "robotics", "https://maticrobots.com"),
    ("lever", "cobot", "Collaborative Robotics", "robotics", "https://co.bot"),
    ("ashby", "physicalintelligence", "Physical Intelligence", "robotics", "https://physicalintelligence.company"),
    ("ashby", "skild", "Skild AI", "robotics", "https://skild.ai"),
    ("ashby", "chefrobotics", "Chef Robotics", "robotics", "https://chefrobotics.ai"),
    ("ashby", "neros", "Neros", "robotics", "https://neros.com"),
    ("ashby", "cobot", "Collaborative Robotics", "robotics", "https://co.bot"),
    ("ashby", "standardbots", "Standard Bots", "robotics", "https://standardbots.com"),

    # ---------- software, AI, data ----------
    ("greenhouse", "stripe", "Stripe", "software", "https://stripe.com"),
    ("greenhouse", "databricks", "Databricks", "software", "https://databricks.com"),
    ("greenhouse", "snowflake", "Snowflake", "software", "https://snowflake.com"),
    ("greenhouse", "datadog", "Datadog", "software", "https://datadoghq.com"),
    ("greenhouse", "cloudflare", "Cloudflare", "software", "https://cloudflare.com"),
    ("greenhouse", "mongodb", "MongoDB", "software", "https://mongodb.com"),
    ("greenhouse", "elastic", "Elastic", "software", "https://elastic.co"),
    ("greenhouse", "confluent", "Confluent", "software", "https://confluent.io"),
    ("greenhouse", "hashicorp", "HashiCorp", "software", "https://hashicorp.com"),
    ("greenhouse", "gitlab", "GitLab", "software", "https://gitlab.com"),
    ("greenhouse", "dropbox", "Dropbox", "software", "https://dropbox.com"),
    ("greenhouse", "twilio", "Twilio", "software", "https://twilio.com"),
    ("greenhouse", "plaid", "Plaid", "software", "https://plaid.com"),
    ("greenhouse", "brex", "Brex", "software", "https://brex.com"),
    ("greenhouse", "affirm", "Affirm", "software", "https://affirm.com"),
    ("greenhouse", "robinhood", "Robinhood", "software", "https://robinhood.com"),
    ("greenhouse", "coinbase", "Coinbase", "software", "https://coinbase.com"),
    ("greenhouse", "figma", "Figma", "software", "https://figma.com"),
    ("greenhouse", "airtable", "Airtable", "software", "https://airtable.com"),
    ("greenhouse", "asana", "Asana", "software", "https://asana.com"),
    ("greenhouse", "retool", "Retool", "software", "https://retool.com"),
    ("greenhouse", "scaleai", "Scale AI", "software", "https://scale.com"),
    ("greenhouse", "pinterest", "Pinterest", "software", "https://pinterest.com"),
    ("greenhouse", "reddit", "Reddit", "software", "https://reddit.com"),
    ("greenhouse", "discord", "Discord", "software", "https://discord.com"),
    ("greenhouse", "doordash", "DoorDash", "software", "https://doordash.com"),
    ("greenhouse", "instacart", "Instacart", "software", "https://instacart.com"),
    ("greenhouse", "lyft", "Lyft", "software", "https://lyft.com"),
    ("greenhouse", "samsara", "Samsara", "software", "https://samsara.com"),
    ("greenhouse", "verkada", "Verkada", "software", "https://verkada.com"),
    ("greenhouse", "palantir", "Palantir", "software", "https://palantir.com"),
    ("ashby", "openai", "OpenAI", "software", "https://openai.com"),
    ("ashby", "ramp", "Ramp", "software", "https://ramp.com"),
    ("ashby", "anthropic", "Anthropic", "software", "https://anthropic.com"),
    ("ashby", "notion", "Notion", "software", "https://notion.so"),
    ("ashby", "linear", "Linear", "software", "https://linear.app"),
    ("ashby", "vercel", "Vercel", "software", "https://vercel.com"),
    ("ashby", "perplexityai", "Perplexity", "software", "https://perplexity.ai"),
    ("ashby", "huggingface", "Hugging Face", "software", "https://huggingface.co"),
    ("ashby", "cohere", "Cohere", "software", "https://cohere.com"),
    ("ashby", "runwayml", "Runway", "software", "https://runwayml.com"),
    ("ashby", "mistral", "Mistral AI", "software", "https://mistral.ai"),
    ("ashby", "sierraai", "Sierra", "software", "https://sierra.ai"),
    ("lever", "palantir", "Palantir", "software", "https://palantir.com"),
    ("lever", "netflix", "Netflix", "software", "https://netflix.com"),

    # ---------- funds, trading firms, asset managers ----------
    ("greenhouse", "twosigma", "Two Sigma", "fund", "https://twosigma.com"),
    ("greenhouse", "drweng", "DRW", "fund", "https://drw.com"),
    ("greenhouse", "drw", "DRW", "fund", "https://drw.com"),
    ("greenhouse", "imc", "IMC Trading", "fund", "https://imc.com"),
    ("greenhouse", "optiver", "Optiver", "fund", "https://optiver.com"),
    ("greenhouse", "optiverus", "Optiver US", "fund", "https://optiver.com"),
    ("greenhouse", "akunacapital", "Akuna Capital", "fund", "https://akunacapital.com"),
    ("greenhouse", "oldmissioncapital", "Old Mission Capital", "fund", "https://oldmissioncapital.com"),
    ("greenhouse", "headlandstech", "Headlands Technologies", "fund", "https://headlandstech.com"),
    ("greenhouse", "towerresearchcapital", "Tower Research Capital", "fund", "https://tower-research.com"),
    ("greenhouse", "hudsonrivertrading", "Hudson River Trading", "fund", "https://hudsonrivertrading.com"),
    ("greenhouse", "jumptrading", "Jump Trading", "fund", "https://jumptrading.com"),
    ("greenhouse", "fiveringsllc", "Five Rings", "fund", "https://fiveringsllc.com"),
    ("greenhouse", "belvederetrading", "Belvedere Trading", "fund", "https://belvederetrading.com"),
    ("greenhouse", "wolverinetrading", "Wolverine Trading", "fund", "https://wolve.com"),
    ("greenhouse", "balyasny", "Balyasny Asset Management", "fund", "https://bamfunds.com"),
    ("greenhouse", "schonfeld", "Schonfeld", "fund", "https://schonfeld.com"),
    ("greenhouse", "verition", "Verition Fund Management", "fund", "https://verition.com"),
    ("greenhouse", "millenniummanagement", "Millennium", "fund", "https://mlp.com"),
    ("greenhouse", "aqrcapitalmanagement", "AQR Capital", "fund", "https://aqr.com"),
    ("greenhouse", "bridgewaterassociates", "Bridgewater Associates", "fund", "https://bridgewater.com"),
    ("greenhouse", "pointseventytwo", "Point72", "fund", "https://point72.com"),
    ("greenhouse", "point72", "Point72", "fund", "https://point72.com"),
    ("greenhouse", "voleon", "The Voleon Group", "fund", "https://voleon.com"),
    ("greenhouse", "squarepointcapital", "Squarepoint Capital", "fund", "https://squarepoint-capital.com"),
    ("greenhouse", "xtxmarkets", "XTX Markets", "fund", "https://xtxmarkets.com"),
    ("greenhouse", "quantlab", "Quantlab", "fund", "https://quantlab.com"),
    ("greenhouse", "geodecapital", "Geode Capital Management", "fund", "https://geodecapital.com"),
    ("greenhouse", "arrowstreetcapital", "Arrowstreet Capital", "fund", "https://arrowstreetcapital.com"),
    ("greenhouse", "acadian", "Acadian Asset Management", "fund", "https://acadian-asset.com"),
    ("lever", "radixtrading", "Radix Trading", "fund", "https://radix-trading.com"),
    ("lever", "quberesearch", "Qube Research & Technologies", "fund", "https://qube-rt.com"),
    ("ashby", "mavensecurities", "Maven Securities", "fund", "https://mavensecurities.com"),
    ("ashby", "exoduspoint", "ExodusPoint Capital", "fund", "https://exoduspoint.com"),
    ("ashby", "citadel", "Citadel", "fund", "https://citadel.com"),

    # ---------- second verification batch ----------
    ("greenhouse", "diligentrobotics", "Diligent Robotics", "robotics", "https://diligentrobots.com"),
    ("greenhouse", "nimblerobotics", "Nimble Robotics", "robotics", "https://nimble.ai"),
    ("greenhouse", "locusrobotics", "Locus Robotics", "robotics", "https://locusrobotics.com"),
    ("greenhouse", "motional", "Motional", "robotics", "https://motional.com"),
    ("greenhouse", "divergent", "Divergent Technologies", "robotics", "https://divergent3d.com"),
    ("greenhouse", "tulip", "Tulip Interfaces", "robotics", "https://tulip.co"),
    ("greenhouse", "fortrobotics", "FORT Robotics", "robotics", "https://fortrobotics.com"),
    ("ashby", "monumental", "Monumental", "robotics", "https://monumental.co"),
    ("ashby", "reflexrobotics", "Reflex Robotics", "robotics", "https://reflexrobotics.com"),
    ("lever", "osaro", "Osaro", "robotics", "https://osaro.com"),
    ("greenhouse", "walleyecapital", "Walleye Capital", "fund", "https://walleyecapital.com"),
    ("greenhouse", "marshallwace", "Marshall Wace", "fund", "https://mwam.com"),
    ("greenhouse", "mangroup", "Man Group", "fund", "https://man.com"),
    ("greenhouse", "winton", "Winton", "fund", "https://winton.com"),
    ("greenhouse", "gsacapital", "GSA Capital", "fund", "https://gsacapital.com"),
    ("greenhouse", "virtu", "Virtu Financial", "fund", "https://virtu.com"),
    ("greenhouse", "flowtraders", "Flow Traders", "fund", "https://flowtraders.com"),
    ("greenhouse", "vaticlabs", "Vatic Labs", "fund", "https://vaticlabs.com"),
    ("ashby", "hrt", "Hudson River Trading", "fund", "https://hudsonrivertrading.com"),
    ("greenhouse", "mercury", "Mercury", "software", "https://mercury.com"),
    ("greenhouse", "gusto", "Gusto", "software", "https://gusto.com"),
    ("greenhouse", "cockroachlabs", "Cockroach Labs", "software", "https://cockroachlabs.com"),
    ("greenhouse", "starburst", "Starburst", "software", "https://starburst.io"),
    ("greenhouse", "fivetran", "Fivetran", "software", "https://fivetran.com"),
    ("ashby", "replit", "Replit", "software", "https://replit.com"),
    ("ashby", "modal", "Modal", "software", "https://modal.com"),
    ("ashby", "pinecone", "Pinecone", "software", "https://pinecone.io"),
    ("ashby", "supabase", "Supabase", "software", "https://supabase.com"),
    ("ashby", "neon", "Neon", "software", "https://neon.tech"),
    ("ashby", "render", "Render", "software", "https://render.com"),
    ("ashby", "railway", "Railway", "software", "https://railway.app"),
    ("ashby", "hex", "Hex", "software", "https://hex.tech"),
]


def main() -> int:
    client = Client()
    kept, dropped = [], []
    print(f"Probing {len(CANDIDATES)} candidate boards...\n")
    seen_company: set[tuple[str, str]] = set()

    for provider, slug, name, category, website in CANDIDATES:
        jobs, err = fetch_board(client, provider, slug)
        if jobs is None:
            dropped.append((provider, slug, name, err))
            print(f"  drop  {provider:11} {slug:28} {err}")
            continue
        interns = sum(1 for j in jobs if looks_like_internship(j.get("title", "")))
        key = (name.lower(), provider)
        if key in seen_company:
            dropped.append((provider, slug, name, "duplicate company+provider"))
            continue
        seen_company.add(key)
        kept.append({
            "name": name, "provider": provider, "slug": slug,
            "category": category, "website": website, "enabled": True,
            "verified_jobs": len(jobs), "verified_internships": interns,
        })
        print(f"  keep  {provider:11} {slug:28} {len(jobs):4} jobs, {interns:3} internship-titled")

    doc = {
        "# note": "Generated by tools/verify_companies.py. Every slug here returned "
                  "data when last probed. Add a candidate to that script and rerun.",
        "companies": kept,
    }
    out = CONFIG_DIR / "companies.yaml"
    with out.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=100)

    by_cat: dict[str, int] = {}
    for c in kept:
        by_cat[c["category"]] = by_cat.get(c["category"], 0) + 1
    print(f"\nVerified {len(kept)} boards, dropped {len(dropped)}.")
    print("By category:", by_cat)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
