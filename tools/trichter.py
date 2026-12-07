"""Trichter-Diagnose: wie viele Titel ueberstehen jede Filterstufe. Aufruf: python tools/trichter.py data/laeufe/<stichtag>/screening.json"""
import json,sys
d=json.load(open(sys.argv[1]))
T=[e for e in d['titel'] if e['status']!='keine_daten']
print('Pool-Titel mit Daten:',len(T))
s1=[e for e in T if e['earnings']['status']!='ausschluss'];print('nach Earnings-Ausschluss:',len(s1))
s2=[e for e in s1 if not e['setup']['kein_trade']];print('nach Hebel/ADX-Sperre:',len(s2))
s3=[e for e in s2 if e['erfuellt']==5];print('nach 5/5 Technik:',len(s3),[e['ticker'] for e in s3])
s4=[e for e in s3 if e['setup']['crv']>=2];print('nach CRV>=2:',len(s4))
print('--- je Kriterium einzeln (von',len(T),')')
for k in T[0]['kriterien']: print(k, sum(e['kriterien'][k] for e in T))
print('CRV>=2:',sum(e['setup']['crv']>=2 for e in T),' CRV>=1.5:',sum(e['setup']['crv']>=1.5 for e in T))
import statistics as st
print('CRV Median',st.median(e['setup']['crv'] for e in T),'Risiko%-Median',st.median(e['setup']['risiko_pct'] for e in T),'Chance%-Median',st.median(e['setup']['chance_pct'] for e in T))
print('Technik>=4:',sum(e['erfuellt']>=4 for e in T),' >=3:',sum(e['erfuellt']>=3 for e in T))
