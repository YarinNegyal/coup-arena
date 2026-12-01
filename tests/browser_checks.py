"""Optional frontend QA. Requires Playwright and installed Edge; no production dependency.
Run: py tests/browser_checks.py. Screenshots are written to .tmp/visual.
"""
import copy
import functools
import json
from pathlib import Path
import re
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tmp/qa'))
sys.path.insert(0, str(ROOT))


def main():
    from playwright.sync_api import sync_playwright
    from engine import CoupGame, Entrant
    from bots import greedy
    output = ROOT / '.tmp/visual'
    output.mkdir(exist_ok=True, parents=True)

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *_args): pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT/'website')))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    failures, errors, covered = [], [], set()
    checks = 0

    def check(condition, label):
        nonlocal checks
        checks += 1
        if not condition:
            failures.append(label)
            print('FAIL:', label, flush=True)

    def upload(page, record):
        page.locator('#file').set_input_files({'name':'qa-match.json','mimeType':'application/json','buffer':json.dumps(record).encode()})
        page.wait_for_timeout(80)

    def seek(page, step):
        page.locator('#seek').evaluate('(el,v)=>{el.value=v;el.dispatchEvent(new Event("input",{bubbles:true}))}', step)

    def geometry(page):
        return page.evaluate('''() => {
          const rect = e => {const r=e.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom}};
          const seats=[...document.querySelectorAll('.seat')].map(rect),board=rect(document.querySelector('.table')),dock=rect(document.querySelector('.commentary-dock'));
          const overlap=(a,b)=>a.x<b.right-1&&a.right>b.x+1&&a.y<b.bottom-1&&a.bottom>b.y+1;
          return {overflow:document.documentElement.scrollWidth>innerWidth+1, collisions:seats.some((a,i)=>seats.some((b,j)=>i<j&&overlap(a,b))),outside:seats.some(s=>s.x<board.x||s.right>board.right||s.y<board.y||s.bottom>board.bottom),dock:seats.some(s=>overlap(s,dock))};
        }''')

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='msedge', headless=True,args=['--disable-features=CalculateNativeWinOcclusion','--disable-background-timer-throttling','--disable-renderer-backgrounding'])
            page = browser.new_page(viewport={'width':1440,'height':1050})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base+'/viewer.html')
            demo = json.loads(page.locator('#demo').text_content())
            lost = next(i for i,e in enumerate(demo['events']) if e['type']=='lost_influence')
            check(demo['events'][lost]['role'] not in page.locator('.entry').nth(lost).inner_text(), 'future timeline hides cards')
            check(page.locator('#winner').inner_text()=='—', 'winner metadata remains concealed')
            page.locator('#next').focus()
            page.keyboard.press('Space')
            check(page.locator('#counter').inner_text().startswith('2 /'), 'Space activates focused Next button')
            check(page.locator('#file').evaluate('(e)=>getComputedStyle(e).display')!='none', 'file input is focusable')

            records=[demo]+[json.loads(f.read_text()) for f in (ROOT/'website/replays').glob('*.json')]
            for ri,record in enumerate(records):
                print('Checking replay',ri,len(record['events']),'events',flush=True)
                upload(page, record)
                check(not page.locator('#loadError').inner_text(), f'replay {ri} loads')
                states=page.evaluate('''record=>record.events.map((event,i)=>{
                    const seek=document.getElementById('seek');seek.value=i;seek.dispatchEvent(new Event('input',{bubbles:true}));
                    return {cards:[...document.querySelectorAll('.card-hand .face-name')].map(n=>n.textContent),hidden:document.querySelectorAll('.court-card.back').length,banner:document.getElementById('revealBanner').textContent,champion:document.querySelectorAll('.champion-seal').length};
                })''',record)
                for i,(e,state) in enumerate(zip(record['events'],states)):
                    covered.add(e['type']+(':'+e['action'] if e.get('action') else ''))
                    expected=[role for p in e['players'] for role in p['revealed']]
                    actual=state['cards']
                    check(actual==expected, f'public cards match replay {ri} event {i}')
                    check(state['hidden']==sum(p['influence'] for p in e['players']), f'hidden count replay {ri} event {i}')
                    if e['type']=='challenge' and e['truthful']:
                        check('SHUFFLED BACK' in state['banner'], 'verified claim is temporary')
                    if e['type']=='winner':
                        check(state['champion']==1, 'champion reveal exists')
                if ri==1: page.screenshot(path=str(output/'champion-desktop.png'),full_page=True)

            # Movement comes from actual deltas and fits within the current event interval.
            for kind,action in [('resolved','steal'),('resolved','tax'),('paid',None),('exchanged',None),('block',None),('challenge',None),('lost_influence',None),('eliminated',None)]:
                found=next(((r,i) for r in records for i,e in enumerate(r['events']) if i and e['type']==kind and (action is None or e.get('action')==action)),None)
                check(found is not None,f'fixture covers {kind}:{action}')
                if not found: continue
                record,i=found
                upload(page,record)
                page.locator('#speed').select_option('1600')
                seek(page,i-1)
                page.locator('#next').dispatch_event('click')
                e=record['events'][i]
                if kind=='resolved' and action=='steal':
                    delta=e['players'][e['player']]['coins']-record['events'][i-1]['players'][e['player']]['coins']
                    check(page.locator('.flying-coin').count()==delta,'steal amount matches actual transfer')
                    check(page.locator('.flying-coin').evaluate_all('(ns)=>ns.every(n=>n.dataset.from!==n.dataset.to)'), 'coins travel between distinct endpoints')
                if kind=='exchanged': check(page.locator('.flying-card').count()==2,'exchange has two hidden cards')
                if kind=='paid': check(page.locator('.flying-coin').count()==e['coins'],'payment motion matches cost')
                if kind=='challenge':
                    check(page.locator('#event').inner_text()=='A claim under scrutiny','challenge suspense first')
                    page.wait_for_timeout(750)
                    check(page.locator('#event').inner_text()!='A claim under scrutiny','challenge resolves')
                page.locator('#speed').select_option('220')
                seek(page,i-1)
                page.locator('#next').dispatch_event('click')
                page.wait_for_timeout(450)
                check(page.locator('#motionLayer').evaluate('(e)=>e.getAnimations({subtree:true}).filter(a=>a.playState==="running").length')==0,f'fast motion completes {kind}')
                seek(page,0)
                check(page.locator('#motionLayer').locator('*').count()==0,'seek cancels motion')

            # Invalid imports retain the previous valid match, including markup-like numbers.
            upload(page,demo)
            for mutate in ('coins','role','influence','id','events'):
                bad=copy.deepcopy(demo)
                if mutate=='coins': bad['events'][0]['players'][0]['coins']='<img src=x onerror=alert(1)>'
                elif mutate=='role': bad['events'][0]['players'][0]['revealed']=['Unknown']
                elif mutate=='influence': bad['events'][0]['players'][0]['influence']=100
                elif mutate=='id': bad['events'][1]['player']=999
                else: bad['events']=[]
                upload(page,bad)
                check(bool(page.locator('#loadError').inner_text()),f'invalid {mutate} rejected')
                check(page.locator('.seat').count()==4,'previous match retained after invalid import')

            # Actual engine-generated seat counts, plus deliberately long display names.
            for n in (2,3,4,5,6):
                game=CoupGame([Entrant('A very long competitor name with many words '+str(i),greedy) for i in range(n)],seed=42)
                game.play()
                record=game.replay()
                upload(page,record)
                check(not page.locator('#loadError').inner_text(),f'{n}-seat engine replay loads')
                for width in (1440,1024,768,390,320):
                    page.set_viewport_size({'width':width,'height':1000})
                    page.wait_for_timeout(100)
                    state=geometry(page)
                    check(not any(state.values()),f'{n} seats fit {width}px: {state}')
                    if n==4 and width in (1440,768,390,320):page.screenshot(path=str(output/f'viewer-{width}.png'),full_page=True)
            upload(page,demo)
            page.emulate_media(reduced_motion='reduce')
            seek(page,2)
            page.locator('#next').click()
            check(page.locator('#motionLayer').locator('*').count()==0,'reduced motion removes flights')
            check(page.locator('.just-revealed').evaluate_all('(ns)=>ns.every(n=>getComputedStyle(n).animationName==="none")'),'reduced motion removes flips')
            page.emulate_media(reduced_motion='no-preference')

            for width in (1440,768,390,320):
                print('Checking site width',width,flush=True)
                page.set_viewport_size({'width':width,'height':1000})
                for route in ('home','rules','build','tournament','arena'):
                    page.goto(base+'/#'+route)
                    page.bring_to_front()
                    page.wait_for_timeout(180)
                    check(page.locator('[data-page="'+route+'"]').is_visible(),f'navigation {route} {width}')
                    check(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),f'no horizontal overflow {route} {width}')
                    print('Capture',route,width,flush=True)
                    page.screenshot(path=str(output/f'{route}-{width}.png'),full_page=True,animations='disabled',timeout=15000)
                    if route=='arena':
                        frame=page.frame_locator('#replayFrame')
                        frame.locator('#play').wait_for()
                        page.wait_for_timeout(150)
                        check(page.locator('#replayFrame').evaluate('(e)=>e.clientHeight>=e.contentDocument.querySelector(".shell").getBoundingClientRect().height-2'),f'embed fits content {width}')
                page.goto(base+'/#rules')
                page.locator('.section-nav a').first.click()
                check(page.locator('#rules').is_visible(),'rules chapter link keeps rules active')
                page.locator('.skip-link').focus()
                page.keyboard.press('Enter')
                check(page.locator('#rules').is_visible(),'skip link preserves current section')

            page.goto(base+'/#tournament')
            page.wait_for_timeout(200)
            check('Published simulation' in page.locator('#leaderboardNote').inner_text(),'published results provenance is correct')
            report=json.loads((ROOT/'website/results/public_tournament.json').read_text())
            page.locator('#leaderboardFile').set_input_files({'name':'results.json','mimeType':'application/json','buffer':json.dumps(report).encode()})
            page.wait_for_timeout(100)
            check('Imported' in page.locator('#leaderboardNote').inner_text(),'standings JSON import')
            page.locator('#resetResults').click()
            check(page.locator('#metricGames').inner_text()==f"{report['games']:,}",'sample reset')
            for path in ('downloads/bot_template.py','results/public_tournament.json','replays/sample_match.json'):
                check(page.request.get(base+'/'+path).status==200,'asset HTTP '+path)
            page.goto(base+'/viewer.html?replay=replays/published_highlight_01.json')
            page.wait_for_function('document.getElementById("loaded").textContent==="Featured match"')
            check(page.locator('#loadError').inner_text()=='','featured match loading')
            check(not errors,'no browser JavaScript errors: '+str(errors))
            browser.close()
    finally:
        server.shutdown()
    summary={'checks':checks,'failures':failures,'console_errors':errors,'events_covered':sorted(covered)}
    (output/'report.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2),flush=True)
    if failures: raise SystemExit(1)


if __name__=='__main__': main()
