# Testele asistentului CI/CD

Din rădăcina proiectului rulează `python -m unittest discover -s tests -v`. Sunt suficiente Python și biblioteca standard. Datele demonstrative sunt citite local.

Testele pentru analyze_log, scan_repository și classify_file sunt active. Scannerul necesită Python 3.12 sau mai nou. Clasele pentru schelete sunt marcate cu @unittest.skip. Când începi o etapă, elimină decoratorul de deasupra clasei respective și rulează testele înainte să scrii funcția. Un test omis nu confirmă că funcția merge.

| Etapă | Clasă de test | Modul |
| --- | --- | --- |
| V1 | ScannerTests | analyzers/repository_analyzer.py |
| V2 | ClassificationTests | analyzers/repository_analyzer.py |
| V3 | RankingTests | context/relevance_scorer.py |
| V4 | ExtractionTests | context/content_extractor.py |
| V5 | RelationshipTests | context/relationships.py |
| V6 | BudgetTests | context/budget.py |
| Integrare | IntegrationTests | context/context_selector.py |

Pentru V1 și V2 rulează `python -m unittest tests.test_repository -v`. Inventarul conține câte o listă sortată după cale pentru fiecare categorie, inclusiv cele goale. Căile din inventar sunt relative cu separator / . Pentru clasificare, tiparele care conțin / se aplică întregii căi, celelalte numelui. Prima potrivire câștigă. Ponderile din config/rules.json sunt ipoteze inițiale.

Logurile sunt exemple sintetice. În demo, requests apare doar în requirements-dev.txt. Workflow-ul instalează requirements.txt. Pentru un al doilea caz păstrează același mesaj de eroare, instalează lista de dezvoltare și elimină requests din ea într-o copie separată. Nu folosi aceste exemple de dezvoltare drept evaluare finală.
