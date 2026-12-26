# Analiză locală A și B

Din rădăcina proiectului, cu Python 3.12 sau mai nou, rulează `python main.py --demo all`.
Pentru un singur exemplu folosește `python main.py --demo mixed`. Adaugă `--mode a`, `--mode b` sau `--mode ab` pentru a izola strategiile. În modul demo sunt activate implicit A și B. Fără demo rămâne valabilă configurația din `config/feature_flags.json`.

| Caz | Ce verifică |
| --- | --- |
| python | requests apare doar în lista alternativă |
| declared | requests este declarat, deși importul eșuează |
| maven | POM și importul Java pentru Jackson |
| dotnet | ProjectReference și namespace-ul Newtonsoft |
| node | npm start, CommonJS și express |
| docker | COPY relativ la contextul service, cu Dockerfile în infra |
| legacy | Referințe textuale în BAT și COBOL |
| mixed | Job Python + TypeScript. Pachetul apare într-un alt subproiect |

Logurile sunt simulate. Aceste fișiere sunt date de test. Analizorul nu lansează build-uri și nu instalează pachetele proiectelor.
Comanda `python main.py --repo sample_repositories/node_demo --log sample_logs/node.log --mode ab` analizează un singur job local.
Fișierul `sample_logs/cases.json` descrie așteptările. Un caz trece dacă sunt găsite tehnologia, fișierele așteptate și verdictul pentru strategiile active.

## Limite

A pornește din antete Run și căi relative la rădăcina proiectului. Referințele statice sunt candidate, inclusiv fișierele sursă din modulele Maven și .NET. O cale referită poate lipsi fizic.
B analizează prima eroare de resursă recunoscută. Verifică declarațiile din configurațiile găsite, nu disponibilitatea în runner. Mapările de namespace cunoscute sunt în config/missing_information.json.
Comenzile shell compuse, profilurile de build, restaurarea tranzitivă a pachetelor externe, căile dinamice și regulile complete .dockerignore nu sunt evaluate. Pentru COPY se folosesc căi explicite. Fișierele analizate ca text se limitează la 2 MB. Un verdict incert înseamnă că dovezile nu sunt suficiente.
