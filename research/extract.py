import re,sys,json
from pathlib import Path
def clean(raw):
    raw=re.sub(r'【\d+†(?:Image|iframe)[^】]*】',' ',raw)
    body=' '.join(re.findall('^L[0-9]+: (.*)$',raw,re.M))
    body=re.sub(r'【[0-9]+†([^†】]*)(?:†[^】]*)?】',r' \1 ',body)
    body=re.sub(r'\b(?:Image|iframe|Input|Button|Select)\b:?', ' ',body)
    body=re.sub(r'\s+',' ',re.sub(r'[\[\]*#]+',' ',body)).strip().lower().replace('ё','е')
    return body[:6000]

rules=json.loads((Path(__file__).parent/'inputs/patterns.json').read_text('utf-8'))
def extract(content):
    if not re.search(r'^L\d+: ',content,re.M):
        content='L0: '+' '.join(content.splitlines())
    text=clean(content)
    return {name:(m.end(), m.group()) if (m:=re.search(rx,text)) else None for name,rx in rules.items()}
if __name__=='__main__':
    if len(sys.argv)<2:sys.exit('Пример запуска: python extract.py F001.txt')
    print(json.dumps(extract(Path(sys.argv[1]).read_text('utf-8-sig')),ensure_ascii=False,indent=2))
