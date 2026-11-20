import re
text = open('D:/final/agentforge/workspace/1/prototype/v1/index.html', encoding='utf-8').read()
screens = re.findall(r'id="screen-([^"]+)"', text)
stores = re.findall(r'data-store="([^"]+)"', text)
print(f"Screens ({len(screens)}):", screens)
print(f"Stores ({len(stores)}):", stores)
for s in screens:
    # Print section inside
    match = re.search(r'id="screen-' + re.escape(s) + r'"[^>]*>(.*?)</section>', text, re.DOTALL)
    if match:
        content = match.group(1)
        subheadings = re.findall(r'<h[1-3]>([^<]+)</h[1-3]>', content)
        has_muted = 'No items yet' in content
        print(f"  [{s}] subheadings: {subheadings} | has 'No items yet': {has_muted}")
