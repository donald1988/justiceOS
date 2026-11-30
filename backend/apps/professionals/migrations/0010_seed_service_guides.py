# ruff: noqa: E501
"""General, jurisdiction-neutral guide content for the Legal Services pages.

This is orientation material only: what an area covers and what to gather before a first
consultation. It deliberately avoids rules, deadlines, outcomes or advice, which vary by
jurisdiction and must come from a qualified professional. Editable later in the Django admin.
"""

from django.db import migrations

GUIDES = {
    "CRIMINAL_DEFENSE": (
        "Representation for people investigated for, or charged with, a criminal offence — from first police contact through trial, sentencing and appeal.",
        ["Arrest, questioning or a police summons", "Charges for traffic, drug, theft, assault or fraud offences", "Bail and release conditions", "Plea discussions, trial and sentencing", "Appeals and record expungement where available"],
        ["Any charge sheet, summons, citation or bail papers", "Dates of arrest and upcoming court appearances", "Names of any co-accused or witnesses", "Avoid discussing the facts with anyone but your lawyer"],
    ),
    "PERSONAL_INJURY": (
        "Claims for compensation when someone is hurt because of another person's or organization's conduct.",
        ["Road traffic collisions", "Workplace and premises accidents", "Defective products", "Medical negligence", "Wrongful death claims"],
        ["Date, place and a short account of what happened", "Medical records, bills and photos of injuries", "Insurance details and any correspondence with insurers", "Names of witnesses and any police or incident report"],
    ),
    "IMMIGRATION": (
        "Help with visas, residence, citizenship, asylum and the procedures for entering, staying in or leaving a country.",
        ["Work, study and family visas", "Permanent residence and citizenship", "Asylum and refugee protection", "Removal or deportation proceedings", "Employer sponsorship and compliance"],
        ["Passport and current visa or residence documents", "Any letters or decisions from immigration authorities", "Your immigration history (entries, exits, previous applications)", "Upcoming hearing or expiry dates"],
    ),
    "FAMILY_LAW": (
        "Legal matters arising from family relationships — separation, children, support and property between partners.",
        ["Divorce, separation and annulment", "Child custody, parenting time and relocation", "Child and spousal support", "Division of property and debts", "Protection orders, adoption and guardianship"],
        ["Marriage or partnership certificate and children's birth certificates", "Any existing agreements or court orders", "A summary of income, assets and debts", "Any safety concerns you want the lawyer to know about first"],
    ),
    "CORPORATE": (
        "Formation, governance and transactions of companies and other business entities.",
        ["Choosing and setting up a business structure", "Shareholder and partnership agreements", "Mergers, acquisitions and investments", "Board and corporate governance matters", "Regulatory filings and compliance"],
        ["Company registration documents and articles", "Existing shareholder or partnership agreements", "A short description of the transaction or question", "Key dates (signing, closing, filing deadlines)"],
    ),
    "EMPLOYMENT": (
        "The relationship between employers and workers — contracts, workplace rights, discipline and dismissal.",
        ["Unfair or wrongful dismissal", "Discrimination, harassment and retaliation", "Wages, overtime and benefits", "Employment contracts and restrictive covenants", "Workplace policies and investigations"],
        ["Employment contract, offer letter and handbook", "Pay slips and any termination letter", "A timeline of the key events", "Emails or messages related to the issue"],
    ),
    "CIVIL_LITIGATION": (
        "Resolving non-criminal disputes between people or organizations through negotiation, mediation or the courts.",
        ["Contract and payment disputes", "Property and neighbour disputes", "Debt recovery", "Defamation and other civil wrongs", "Enforcing or challenging judgments"],
        ["The contract or documents at the heart of the dispute", "Letters, demands or court papers you have received", "A timeline and the amount in dispute", "Names of all parties involved"],
    ),
    "REAL_ESTATE": (
        "Buying, selling, leasing, financing and developing land and buildings.",
        ["Residential and commercial purchases and sales", "Leases and landlord–tenant issues", "Title, boundaries and easements", "Mortgages and refinancing", "Zoning, planning and construction"],
        ["Purchase agreement, lease or title documents", "Property address and any survey or inspection report", "Mortgage or financing paperwork", "Key dates (closing, notice periods)"],
    ),
    "BANKRUPTCY": (
        "Options for individuals and businesses that cannot pay their debts, including restructuring and formal insolvency.",
        ["Personal bankruptcy and debt relief", "Business restructuring and reorganization", "Creditor claims and collections", "Foreclosure and repossession", "Negotiating with creditors"],
        ["A list of debts and creditors with amounts", "Recent income, expense and asset information", "Any demand letters, lawsuits or garnishment notices", "Recent tax returns"],
    ),
    "ESTATE_PLANNING": (
        "Planning how your property and care decisions are handled during your life and after death, and administering estates.",
        ["Wills and testaments", "Trusts", "Powers of attorney and health-care directives", "Probate and estate administration", "Succession planning for family businesses"],
        ["A list of assets, debts and beneficiaries", "Any existing will, trust or power of attorney", "Names of people you would trust as executor or guardian", "Questions about family circumstances to discuss"],
    ),
    "TAX": (
        "Personal and business tax planning, compliance and disputes with tax authorities.",
        ["Tax planning for individuals and businesses", "Audits and assessments", "Disputes and appeals with tax authorities", "Cross-border and international tax", "Tax aspects of transactions and estates"],
        ["Recent tax returns and assessments", "Letters from the tax authority", "Financial statements or records relevant to the question", "Response deadlines stated in any notice"],
    ),
    "INTELLECTUAL_PROPERTY": (
        "Protecting and enforcing rights in creations, brands and inventions.",
        ["Trademarks and brand protection", "Copyright and licensing", "Patents and inventions", "Trade secrets and confidentiality", "Infringement disputes"],
        ["Examples of the work, brand or invention", "Any registrations or applications already filed", "Licences or agreements involving the rights", "Evidence of any suspected infringement"],
    ),
    "HEALTHCARE": (
        "Legal issues for patients, practitioners and organizations in the health sector.",
        ["Patient rights and consent", "Licensing and professional discipline", "Health-care regulatory compliance", "Health data and privacy", "Contracts between providers and payers"],
        ["Relevant medical, licensing or regulatory correspondence", "Policies or contracts involved", "A timeline of events", "Any response deadlines"],
    ),
    "GENERAL_PRACTICE": (
        "Professionals who handle a broad range of everyday legal matters and can refer you to a specialist when needed.",
        ["Everyday contracts and letters", "Small disputes", "Simple wills and powers of attorney", "Initial advice before choosing a specialist"],
        ["A short description of your situation", "Any documents you have received or signed", "Key dates", "Names of other people involved"],
    ),
    "COMMERCIAL": (
        "The legal side of doing business — contracts, trading relationships and commercial disputes.",
        ["Drafting and reviewing commercial contracts", "Supply, distribution and agency agreements", "Terms and conditions", "Commercial disputes and debt recovery", "Cross-border trade"],
        ["The contract or draft under discussion", "Correspondence with the other business", "What you want to achieve and any deadline", "Names of all businesses involved"],
    ),
    "ARBITRATION": (
        "Resolving disputes outside the courts through arbitration, mediation and other alternative dispute resolution.",
        ["Commercial and investment arbitration", "Mediation and negotiated settlement", "Arbitration clauses in contracts", "Enforcing or challenging arbitral awards"],
        ["The contract and its dispute-resolution clause", "Notices of dispute or arbitration", "A summary of the dispute and amounts involved", "Names of all parties"],
    ),
    "ADMINISTRATIVE": (
        "Dealings with government bodies — permits, benefits, public procurement and challenging official decisions.",
        ["Appeals against government decisions", "Licences and permits", "Social benefits and public services", "Public procurement", "Constitutional and public-law questions"],
        ["The decision or letter from the authority", "Your application and supporting documents", "Any appeal or response deadline stated", "Previous correspondence with the authority"],
    ),
    "BANKING_FINANCE": (
        "Lending, financial transactions and the regulation of banks and financial services.",
        ["Loans and security agreements", "Project and asset finance", "Financial regulation and compliance", "Payments and fintech", "Disputes with financial institutions"],
        ["Loan or facility agreements", "Statements and correspondence with the institution", "A summary of the transaction or issue", "Key dates"],
    ),
    "HUMAN_RIGHTS": (
        "Protecting fundamental rights and freedoms before national courts and regional or international bodies.",
        ["Discrimination and equality", "Freedom of expression and assembly", "Detention and fair-trial rights", "Complaints to human-rights commissions and courts", "Rights of refugees and minorities"],
        ["A timeline of what happened", "Any decisions, letters or court papers", "Names of the people or bodies involved", "Any deadlines you have been told about"],
    ),
}


def seed_guides(apps, schema_editor):
    PracticeArea = apps.get_model("professionals", "PracticeArea")
    for code, (summary, matters, checklist) in GUIDES.items():
        PracticeArea.objects.filter(code=code, summary="").update(
            summary=summary, typical_matters=matters, preparation_checklist=checklist
        )


class Migration(migrations.Migration):
    dependencies = [("professionals", "0009_intake_and_service_guides")]

    operations = [migrations.RunPython(seed_guides, migrations.RunPython.noop)]
