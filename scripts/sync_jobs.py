import json, re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright

SEARCH = 'https://careers.gene.com/us/en/search-results?keywords=%23ComputationCoE'
OUT, META = Path('roles.json'), Path('sync-meta.json')

def focus(title):
    t = title.lower()
    if 'lab automation' in t or 'robot' in t or 'autonomous lab' in t: return 'Lab Automation & Robotics'
    if 'agent' in t: return 'Agentic AI'
    if 'protein' in t or 'antibody' in t or 'biologic' in t: return 'Protein & Biologics ML'
    if any(x in t for x in ('reasoning', 'foundation', 'frontier')): return 'Foundation & Reasoning Models'
    if any(x in t for x in ('molecule', 'molecular', 'synthesis', 'therapeutics discovery', 'structure')): return 'Molecular Design & Discovery'
    if any(x in t for x in ('biology', 'genomic', 'translation', 'perturbation')): return 'Biology & Translation'
    if any(x in t for x in ('engineer', 'devops', 'infra')): return 'ML Engineering & Infrastructure'
    if any(x in t for x in ('product', 'head', 'leader')): return 'Scientific Product Leadership'
    return 'Computational Sciences'

def org(title):
    t = title.lower()
    if 'autonomous lab accelerator' in t: return 'Roche Autonomous Lab Accelerator'
    if 'ai for drug discovery' in t or 'aidd' in t: return 'AI for Drug Discovery'
    if 'ai for biology' in t or 'ai biology' in t or 'aibt' in t or 'braid' in t: return 'AI for Biology & Translation'
    return 'Computational Sciences CoE'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width':1440, 'height':1200})
    page.goto(SEARCH, wait_until='domcontentloaded', timeout=90000)
    heading = page.get_by_role('heading', name=re.compile(r'SHOWING\s+\d+\s+RESULTS', re.I))
    heading.wait_for(timeout=60000)
    summary = heading.inner_text()
    match = re.search(r'SHOWING\s+([\d,]+)\s+RESULTS', summary, re.I)
    if not match or '#computationcoe' not in summary.lower(): raise RuntimeError('Cannot verify search result count and keyword')
    total = int(match.group(1).replace(',', ''))
    if total == 0: raise RuntimeError('No results: leaving the previous list in place for review')
    found = {}
    while True:
        links = page.locator('a[data-ph-at-id="job-link"]')
        links.first.wait_for(timeout=30000)
        page_ids = []
        for a in links.all():
            href = a.get_attribute('href') or ''
            m = re.search(r'(20\d{4}-\d{6})', href)
            if not m: raise RuntimeError(f'Unrecognized job link: {href}')
            req = m.group(1)
            title = ' '.join(a.inner_text().split())
            title = re.sub(r'\s+Job ID is\s+20\d{4}-\d{6}.*$', '', title, flags=re.I).strip()
            if not title or req in found: raise RuntimeError(f'Empty title or duplicate requisition: {req}')
            card = a.locator('xpath=ancestor::li[1]').inner_text()
            loc = re.search(r'Location\s*\n\s*([^\n]+)', card, re.I)
            location = loc.group(1).strip() if loc else 'See official posting'
            found[req] = {'title':title, 'org':org(title), 'location':location, 'req':req, 'url':urljoin(SEARCH, href).split('?')[0], 'focus':focus(title)}
            page_ids.append(req)
        if len(found) == total: break
        if len(found) > total or not page_ids: raise RuntimeError('Unexpected result count')
        next_button = page.get_by_role('button', name='View next page')
        if not next_button.count() or not next_button.is_enabled(): raise RuntimeError(f'Pagination ended at {len(found)} of {total} jobs')
        next_url = next_button.get_attribute('href')
        if not next_url: raise RuntimeError('Next page link missing')
        page.goto(urljoin(SEARCH, next_url), wait_until='domcontentloaded', timeout=90000)
        page.wait_for_function("id => !Array.from(document.querySelectorAll('a[data-ph-at-id=\"job-link\"]')).some(a => a.href.includes(id))", arg=page_ids[0], timeout=30000)
    browser.close()

roles = sorted(found.values(), key=lambda r:r['req'], reverse=True)
OUT.write_text(json.dumps(roles, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
META.write_text(json.dumps({'source':SEARCH,'count':len(roles),'lastSyncedUtc':datetime.now(timezone.utc).isoformat()}, indent=2)+'\n', encoding='utf-8')
print(f'Validated and synced {len(roles)} jobs')
