# BoloBharo (बोलो, भरो): speak it, fill it

A hands-free, voice-first assistant for India's ASHA health workers, in all 22 scheduled languages plus English. After a newborn home visit (HBNC), the ASHA simply tells BoloBharo about the visit in her own language and words. BoloBharo:

1. understands her free narrative and fills every register the visit touches (HBNC home visit form for baby and mother, postnatal care register, immunisation due list),
2. asks open, grouped follow-ups only for what is missing ("बच्चे की दूध पीना और बुखार के बारे में बताइए"), never a yes/no per field,
3. runs the official danger-sign sweep in one question (the HBNC sepsis signs, which caregivers often miss) and a mother's postnatal check; "sab theek hai" answers a whole group,
4. keeps anything she adds that has no field as a note for the ANM, at any point, including during the read-back ("anything else?" loop),
5. reads back only the numbers and what is abnormal, in her language, and saves only after she says yes; spoken corrections and "पिछला हटाओ" (undo) work anytime,
6. tells mother and baby apart ("माँ को बुखार" vs "बच्चे को बुखार"),
7. applies fixed HBNC rules with three levels (refer now / refer / advise), e.g. any sepsis sign or weight under 1.8 kg means refer now, and alerts the live ANM dashboard.

Clinical sources: HBNC Operational Guidelines 2014, MCP card 2018 (see `forms/hbnc.json`). Conversation design follows lessons from ASHABot (CHI 2025) and FormBharo (2026): narrative first, grouped questions, female peer voice at 0.9× speed, tap answers as a fallback.

The ASHA never types. Every entry is confirmed by her own "yes".

Built for the Scaler × Wispr Flow "India Runs on Voice" hackathon (Healthcare access theme).

## Run it

```bash
docker compose up --build
```

- ASHA voice app: http://localhost:8000
- ANM supervisor dashboard: http://localhost:8000/anm

No API keys or `.env` file are needed. Open it in Chrome or Edge, allow the microphone, pick a language, press **Start visit** and talk. In other browsers, use the type box.

Without Docker: `python server.py` (Python 3.10+, standard library only).

## Languages

| What | No keys | With `SARVAM_API_KEY` |
|---|---|---|
| Built-in prompt packs (spoken questions, read-back, alerts) | Hindi, English, Bengali, Marathi, Telugu, Tamil, Gujarati, Urdu, Kannada, Odia, Malayalam, Punjabi | same 12 |
| Other scheduled languages (Assamese, Maithili, Santali, Kashmiri, Nepali, Sindhi, Konkani, Dogri, Manipuri, Bodo, Sanskrit) | prompts in a related language (e.g. Maithili → Hindi, Kashmiri → Urdu) | prompts translated into the language itself |
| Listening | browser speech recognition for languages the browser supports | Sarvam `saaras:v4` for all 22, with automatic language detection (the app switches language when it hears a different one) |
| Speaking (female voice) | natural female browser voices when the device has them (e.g. Edge's Swara, Pallavi, Shruti); otherwise offline neural female Piper voices in the Docker image (Hindi "priyamvada", Telugu "maya", Malayalam "meera"; the Hindi voice also reads Marathi, Nepali, Konkani, Maithili, Dogri, Bodo, Sanskrit); espeak-ng as a last resort for the rest | Sarvam `bulbul:v3` natural female speaker "roopa" for 11 languages |
| Understanding | multilingual parser: native-script keywords, number words, ordinals and units for the 12 packs, plus digits in any Indic script | plus translation to English for the other languages |

Translations are drafts for native-speaker review.

## Hands-free design

- One tap starts the visit. After that the conversation loops by itself: listen → understand → speak → listen.
- Silence detection ends each turn; quiet turns retry, then pause.
- Tap the orb to interrupt (barge-in), Space bar on desktop.
- Spoken commands: "repeat / फिर से", "new visit / नई विज़िट", "stop / रुको" (and the same in the other packs).
- Chimes and vibration mark when it is listening; the screen stays awake during a visit.
- Replies are always audible: if a browser voice stalls (a known Chrome problem) the app switches to the server voice within 2.5 s. Long replies are spoken sentence by sentence so Chrome does not cut them off. Every reply has a 🔊 replay button, and there is a mute toggle for quiet places.
- A live audio visualizer, progress ring and field cards show what was understood as it happens.

## How it works

```
speech -> transcript -> engine.extract()  -> missing? ask by voice
           (browser or     (multilingual     -> complete? read back in her language
            Sarvam STT)      rules + optional  -> "yes" -> fixed rules -> registers + ANM alert
                             LLM / translation)
```

- `engine.py`: language-neutral extraction (names in any script, "तीसरा दिन", "மூன்றாவது நாள்", "2 কেজি ১০০ গ্রাম", "do kilo chaar sau", negation scoped per symptom including suffix negation like குடிக்கவில்லை), the dialogue state machine, read-back, danger-sign rules and register building.
- `languages.json`: the 23 languages, UI strings, voice commands and shared word lists (yes/no/negation/units/numbers/ordinals).
- `forms/hbnc.json`: everything form-specific: fields, multilingual keywords, prompts per language, rules, registers, schedule. Point the engine at another form (for example a grievance or a shop ledger) by adding a JSON file and setting `BOLOBHARO_FORM`.
- `services.py`: optional Sarvam speech-to-text, text-to-speech and translation, Gemini fallback.
- `server.py`: small standard-library HTTP server and JSON API.
- `static/`: ASHA app and ANM dashboard (plain HTML, CSS and JavaScript).

Run the engine check: `python test_engine.py` (also runs during the Docker build).

## Limits (honest)

- Demo only, with synthetic beneficiaries. No real patient data is stored.
- Danger-sign thresholds are demo values based on common newborn danger signs. They must be verified against NHM HBNC guidelines before any real use. Alerts say "refer – verify", never a diagnosis.
- Writes to a local JSON file, not to RCH/ANMOL (no public write API was found). Integration would be the deployment path.
- Browser speech recognition depends on the browser and needs internet. Dialect accuracy varies, which is why every number is read back for confirmation.
