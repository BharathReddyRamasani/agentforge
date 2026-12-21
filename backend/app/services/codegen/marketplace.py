"""Local classifieds components for compatible role-based listing plans."""
import re


def marketplace(inputs, controls):
    from app.services.codegen.hybrid import control
    scope = inputs["prototype_scope"]
    patterns = {"account": "login|register|auth", "catalog": "feed|browse|catalog|marketplace",
                "detail": "detail", "seller": "seller", "admin": "admin|moderation"}
    slots = {}
    for i, screen in enumerate(scope["screens"]):
        slot = next((name for name, pattern in patterns.items() if re.search(pattern, screen["name"], re.I)), None)
        if not slot or slot in slots:
            return None
        slots[slot] = i
    if set(slots) != set(patterns):
        return None
    records = []
    for row in scope.get("representative_data", []):
        # Listing: title, category, city, $price, condition[, seller]
        match = re.fullmatch(r"(?:Listing:\s*)?([^,]+),\s*([^,]+),\s*([^,]+),\s*\$(\d+(?:\.\d+)?),\s*([^,]+)(?:,\s*([^,]+))?", row.strip(), re.I)
        if not match:
            return None
        title, category, city, price, condition, seller = match.groups()
        slug = re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")
        if not slug or any(item["slug"] == slug for item in records):
            return None
        records.append(dict(title=title, slug=slug, category=category, city=city, price=float(price),
                            condition=condition, seller=seller or ("David", "Priya", "Alex")[len(records) % 3]))
    if not records:
        return None
    categories = [r["category"] for r in records] + ["Mobiles", "Electronics", "Furniture", "Vehicles"]
    cities = [r["city"] for r in records]
    known = {"listing-card-" + r["slug"] for r in records}

    def field(key, title, kind="fill", options=()):
        known.add(key)
        return control(key, {kind}, options, title)

    def button(key, title):
        return field(key, title, "click")

    def output(key, title):
        return field(key, title, "expect")

    sections = {
        "account": f"""
        <div class="actions">{button("register-link","Create profile")}{button("logout-btn","Sign out")}
          {output("user-role-badge","Current role")}</div>
        <small>Demo accounts only. Use fictional details. Changes last until you refresh.</small>
        <div class="grid"><article><h3>Join the community</h3>
        {field("register-name-input","Full name")}{field("register-email-input","Email")}
        {field("register-password-input","Demo password")}{field("register-role-select","Account type","select",["Buyer","Seller","Admin"])}
        {button("register-submit-btn","Register")}</article>
        <article><h3>Welcome back</h3>{field("login-email-input","Email")}{field("login-password-input","Demo password")}
        {button("login-submit-btn","Sign in")}<output id="account-info"></output></article></div>""",
        "catalog": f"""
        {output("home-feed-summary","Available nearby")}
        <div class="grid">{field("search-input","Search listings")}{field("category-filter","Category","select",categories)}
        {field("city-filter","City","select",cities)}{field("max-price-input","Maximum price ($)")}</div>
        <div class="actions">{button("search-btn","Search")}{button("apply-filters-btn","Apply filters")}
        {button("reset-filters-btn","Reset filters")}</div>{output("search-results-summary","Matches")}
        <div id="catalog" class="grid"></div>""",
        "detail": f"""
        <h3 id="item-title">Select an item in the feed</h3><p id="item-description"></p>
        <div class="grid">{output("listing-detail-price","Price")}{output("listing-detail-condition","Condition")}
        {output("listing-detail-city","Location")}{output("listing-detail-seller","Posted by")}</div>
        {field("inquiry-message-input","Message or offer")}{button("send-inquiry-btn","Send inquiry")}
        {output("inquiry-success-message","Message status")}""",
        "seller": f"""
        <div class="actions">{button("dashboard-link","My dashboard")}{button("new-listing-btn","New listing")}
        {button("messages-tab","Inbox")}</div>
        <div class="grid">{output("dashboard-ads-count","My listings")}{output("favorite-count","Saved")}
        {output("dashboard-messages-summary","Messages")}</div>
        <div id="owned" class="grid"></div>
        <div class="actions">{output("listing-price-value","Selected price")}{button("edit-listing-btn","Edit selected")}
        {button("favorite-toggle-btn","Toggle favorite")}</div>
        <div class="panel af-stack"><h3>Listing editor</h3><div class="grid">
        {field("listing-title-input","Listing title")}{field("listing-price-input","Price ($)")}
        {field("listing-condition-select","Condition","select",["New","Like new","Good condition","Used"])}
        {field("listing-city-select","City","select",cities)}{field("listing-category","Category","select",categories)}
        {field("listing-image-upload","Listing photo","upload")}</div>
        {field("listing-description-input","Description")}{button("save-listing-btn","Save listing")}
        <output id="seller-info"></output></div>""",
        "admin": f"""
        {button("admin-dashboard-link","Review activity")}<div class="grid">
        {output("admin-total-users","Registered users")}{output("admin-active-listings","Active listings")}</div>
        <p id="moderation">Register an Admin profile to review flagged items.</p>
        {button("flagged-listing-remove-btn","Remove flagged listing")}""",
    }
    if not set(controls).issubset(known):
        return None
    descriptions = {
        slots["account"]: "Create a demo profile to buy, sell or moderate listings.",
        slots["catalog"]: "Find something nearby. Search by name or narrow your results using the filters.",
        slots["detail"]: "Check the condition and price before messaging the seller.",
        slots["seller"]: "Manage your listings, favorites and conversations.",
        slots["admin"]: "Review marketplace activity and flagged listings.",
    }
    return [sections[k] for k in slots], {"records": [], "actions": {}, "slots": slots, "listings": records,
                                         "descriptions": descriptions}
