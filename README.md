# 🎛️ Pro Tools AudioSuite 리모컨 (아이패드 → iMac)

## 실행 (iMac)
`PT리모컨 시작.command` 더블클릭 (처음엔 오른쪽 클릭 → 열기).
터미널에 **📱 아이패드에서 열 주소**(`https://kartschaerin-droid.github.io/protools-remote/#ptr-…`)가 나오고 클립보드에 복사돼요.
같은 Apple ID면 아이패드 Safari 주소창에 붙여넣기 → 공유 → **홈 화면에 추가**.

- **인터넷 중계**: 버튼 신호가 ntfy.sh를 거쳐 iMac으로 가요. 공용 Wi‑Fi·LTE 어디서든 동작해요.
- 주소 끝 `#ptr-…`는 iMac마다 처음 실행할 때 새로 만들어지는 비밀 채널이에요(`relay.json`, 공개 안 됨). 남에게 알려주지 마세요.
- 채널을 바꾸고 싶으면 `relay.json`을 지우고 다시 실행하세요.
- 같은 Wi‑Fi에서 직접 연결도 그대로 돼요: `http://<iMac IP>:8200`

## 처음 한 번: 손쉬운 사용 권한
시스템 설정 › 개인정보 보호 및 보안 › **손쉬운 사용** 에서 서버를 띄운 앱(**터미널**)을 켜 주세요.
처음 버튼을 누를 때 "System Events 제어" 허용 창이 뜨면 **허용**.

## 들어 있는 버튼 (영화 대사·사운드 믹싱용, 34개)
- **RX · 대사 복원**: Dialogue Isolate, Spectral De-noise, Voice De-noise, De-reverb, Dialogue Contour, Breath Control
- **RX · 클릭·험·치찰음**: De-click, Mouth De-click, De-hum, De-plosive, De-ess, De-clip
- **Waves · 노이즈**: WNS, NS1, Clarity Vx Pro, X-Noise
- **EQ**: Q10, Renaissance EQ, F6, RX EQ
- **다이내믹스·디에서**: C4, C6, Renaissance Comp, Renaissance Vox, DeEsser, Renaissance DeEsser
- **리버브·공간**: Renaissance Reverb, TrueVerb, H-Reverb
- **레벨·유틸리티**: L1, L2, Gain, Normalize, Reverse (Avid 기본)

⚠️ 실제로 갖고 계신 플러그인·버전과 다를 수 있어요. 없는 건 `config.json` 에서 지우면 됩니다.
⚠️ Pro Tools가 설치된 Mac에서 아직 시험해 보지 못해서, 메뉴 위치(카테고리)는 **추정**이에요.
그래도 카테고리에서 못 찾으면 AudioSuite 메뉴 전체에서 이름으로 다시 찾아요.
`RX 12 De-click`처럼 버전이 붙어도 되고, `Q10 Mono`도 찾아요. Mouth De-click과 De-click도 구분해요.
버튼 그림은 제조사 로고예요(출처: `icons/SOURCES.md`).

## 버튼 바꾸기 — `config.json`
```json
{ "id": "w-q10", "category": "eq", "label": "Q10", "vendor": "Waves", "icon": "waves.png",
  "menu": ["AudioSuite", "EQ", "Q10"] }
```
- `menu`: [메뉴바, 카테고리, Pro Tools 메뉴에 보이는 플러그인 이름]
- 실제 메뉴 이름 확인: Pro Tools를 켠 상태에서 `python3 server.py --menu`
- 아이패드 없이 시험: `python3 server.py --test w-q10`
- `categories`: 왼쪽 목록에 나오는 분류. 버튼의 `category`로 묶여요.
- 저장한 뒤 아이패드에서 새로고침만 하면 반영돼요.
