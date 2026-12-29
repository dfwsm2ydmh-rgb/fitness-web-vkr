"""Разметка очищенного текста. Начало и конец считаются с единицы."""
import json,re
from pathlib import Path
RULES=json.loads((Path(__file__).parent/'inputs'/'patterns.json').read_text('utf-8'))
RX={k:re.compile(v) for k,v in RULES.items()}
CONTEXT={
 'Карта или абонемент':r'\s+(?:на )?(?:клубную |фитнес-)?(?:карту|абонемент)\b',
 'Занятие или тренировка':r'\s+на (?:(?:пробн|бесплатн|перв|тестов|персональн|вводн|группов|индивидуальн|открыт|разов)\w* ){0,2}(?:занятие|занятия|тренировку|тренировки)\b',
 'Экскурсия или тур':r'\s+на (?:ознакомительный )?(?:тур|экскурсию)\b',
 'Визит или тест-драйв':r'\s+на (?:(?:пробн|гостев|перв|бесплатн)\w* ){0,2}(?:визит|посещение|тест[ -]драйв)\b'
}
def scan(key,text):
    for f,reg in RX.items():
        for i,m in enumerate(reg.finditer(text),1):
            target,tail,quote=None,None,None
            if f=='signup':
                target='Не уточнено'
                for name,rx in CONTEXT.items():
                    t=re.match(rx,text[m.end():])
                    if t:
                        target=name
                        tail=m.end()+t.end()
                        if i==1:quote=text[m.start():tail]
                        break
            yield (key,f,i,m.start()+1,m.end(),target,tail,quote)
FIELDS=['site_id','feature','seq','char_start','char_end','intent','intent_end','first_phrase']
