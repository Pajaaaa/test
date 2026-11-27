# Můj sklad součástek

Jednoduchá lokální evidence skladových položek. Umožňuje přidávání, úpravy, mazání a hledání. Data se ukládají do souboru `sklad.db` ve stejné složce.

## Spuštění

1. Otevřete terminál v této složce.
2. Spusťte `python server.py`.
3. Otevřete v prohlížeči http://127.0.0.1:8000.

Ukončení: `Ctrl+C`. Pro zálohu zkopírujte soubor `sklad.db`, když je aplikace vypnutá.

Ukázková data lze vložit příkazem `python seed_demo.py`. Pozor: položky se shodným
kódem (SKU) tento příkaz přepíše, ostatní položky nechá bez změny.
