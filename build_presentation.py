"""
build_presentation.py
Generates 8 high-resolution 4K (3840x2160) widescreen presentation slides
for BoloBharo V2 using the Yuppies presentation templates and live application visuals.
"""

import os
import sys
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = r"D:\gg\sarvam\bolobharo"
ASSETS_DIR = os.path.join(BASE_DIR, "presentation_assets")
UPLOADED_DIR = r"C:\Users\ldevi\.gemini\antigravity\brain\dc4cf54d-b287-4473-9f8e-b113a2d6d293\.user_uploaded"

# Template paths
TEMPLATE_INTRO = os.path.join(ASSETS_DIR, "Introduction.png")
TEMPLATE_TITLE_TEXT = os.path.join(ASSETS_DIR, "Title & Text.png")
TEMPLATE_METRICS = os.path.join(ASSETS_DIR, "Metrics.png")
TEMPLATE_QUESTIONS = os.path.join(ASSETS_DIR, "Questions_.png")

# Solution screenshot paths
IMG_ANM_DASHBOARD = os.path.join(UPLOADED_DIR, "media_1795973694562_0a8610ff.png")
IMG_GROWTH_CURVE = os.path.join(UPLOADED_DIR, "media_1795973781266_023cdd07.png")
IMG_FHIR_JSON = os.path.join(UPLOADED_DIR, "media_1795975711345_b1d9b622.png")
IMG_BENEFICIARY_CARD = os.path.join(UPLOADED_DIR, "media_1795975825657_394e6862.png")

# Fonts
FONT_DIR = r"C:\Windows\Fonts"
FONT_BOLD = os.path.join(FONT_DIR, "segoeuib.ttf")
FONT_REGULAR = os.path.join(FONT_DIR, "segoeui.ttf")
FONT_SEMIBOLD = os.path.join(FONT_DIR, "seguisb.ttf")
if not os.path.exists(FONT_SEMIBOLD):
    FONT_SEMIBOLD = FONT_BOLD

def get_font(size, bold=False, semibold=False):
    f_path = FONT_BOLD if bold else (FONT_SEMIBOLD if semibold else FONT_REGULAR)
    return ImageFont.truetype(f_path, size)

def draw_pill_badge(draw, text, x, y, bg_color=(224, 242, 254), text_color=(3, 105, 161), border_color=(186, 230, 253), font_size=32):
    font = get_font(font_size, bold=True)
    bbox = font.getbbox(text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    px = 36
    py = 14
    rect = (x, y, x + tw + px * 2, y + th + py * 2)
    draw.rounded_rectangle(rect, radius=24, fill=bg_color, outline=border_color, width=3)
    draw.text((x + px, y + py - bbox[1]), text, font=font, fill=text_color)
    return rect[3]

def draw_framed_image(base_img, src_img_path, rect, title="BoloBharo System Preview", dark_mode=True):
    x, y, w, h = rect
    draw = ImageDraw.Draw(base_img)
    
    # Outer frame
    frame_bg = (24, 28, 36) if dark_mode else (248, 250, 252)
    border_color = (60, 66, 80) if dark_mode else (226, 232, 240)
    draw.rounded_rectangle((x, y, x + w, y + h), radius=28, fill=frame_bg, outline=border_color, width=4)
    
    # Title bar
    tb_h = 64
    tb_bg = (32, 38, 48) if dark_mode else (241, 245, 249)
    draw.rounded_rectangle((x + 2, y + 2, x + w - 2, y + tb_h), radius=26, fill=tb_bg)
    draw.rectangle((x + 2, y + tb_h - 16, x + w - 2, y + tb_h), fill=tb_bg)
    draw.line((x, y + tb_h, x + w, y + tb_h), fill=border_color, width=2)
    
    # Window control dots
    dots = [(x + 40, y + tb_h // 2, (239, 68, 68)),
            (x + 70, y + tb_h // 2, (245, 158, 11)),
            (x + 100, y + tb_h // 2, (16, 185, 129))]
    for dx, dy, col in dots:
        draw.ellipse((dx - 8, dy - 8, dx + 8, dy + 8), fill=col)
        
    # Title text
    font_tb = get_font(24, semibold=True)
    tb_txt_col = (156, 163, 175) if dark_mode else (100, 116, 139)
    tbbox = font_tb.getbbox(title)
    draw.text((x + 140, y + (tb_h - (tbbox[3] - tbbox[1])) // 2 - tbbox[1]), title, font=font_tb, fill=tb_txt_col)
    
    # Load and place image
    if os.path.exists(src_img_path):
        with Image.open(src_img_path) as im:
            content_x = x + 16
            content_y = y + tb_h + 16
            content_w = w - 32
            content_h = h - tb_h - 32
            
            im_fitted = im.convert("RGBA")
            im_w, im_h = im_fitted.size
            scale = min(content_w / im_w, content_h / im_h)
            new_w = int(im_w * scale)
            new_h = int(im_h * scale)
            im_resized = im_fitted.resize((new_w, new_h), Image.Resampling.LANCZOS)
            
            paste_x = content_x + (content_w - new_w) // 2
            paste_y = content_y + (content_h - new_h) // 2
            base_img.paste(im_resized, (paste_x, paste_y), im_resized)

def draw_feature_card(draw, x, y, w, h, icon, title, desc, accent_color=(37, 99, 235), bg_color=(248, 250, 252)):
    draw.rounded_rectangle((x, y, x + w, y + h), radius=22, fill=bg_color, outline=(226, 232, 240), width=3)
    draw.rounded_rectangle((x, y, x + 14, y + h), radius=10, fill=accent_color)
    
    font_title = get_font(36, bold=True)
    full_title = f"{icon}  {title}"
    draw.text((x + 36, y + 24), full_title, font=font_title, fill=(15, 23, 42))
    
    font_desc = get_font(28)
    words = desc.split(" ")
    lines = []
    cur_line = []
    max_w = w - 60
    for word in words:
        test_line = " ".join(cur_line + [word])
        bbox = font_desc.getbbox(test_line)
        if bbox[2] - bbox[0] > max_w:
            lines.append(" ".join(cur_line))
            cur_line = [word]
        else:
            cur_line.append(word)
    if cur_line:
        lines.append(" ".join(cur_line))
        
    line_y = y + 80
    for line in lines[:3]:
        draw.text((x + 36, line_y), line, font=font_desc, fill=(71, 85, 105))
        line_y += 38

def clean_left_half(img):
    """Fills the left half (0, 0, 1920, 2160) with solid white."""
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 1920, 2160), fill=(255, 255, 255))
    return draw


# ==============================================================================
# SLIDE 1: Executive Title & Vision (Introduction.png)
# ==============================================================================
def make_slide_1():
    img = Image.open(TEMPLATE_INTRO).convert("RGB")
    draw = clean_left_half(img)
    
    # 1. Badge
    draw_pill_badge(draw, "WISPR FLOW HACKATHON 2026 · NATIONAL HEALTH MISSION", 200, 180,
                    bg_color=(224, 242, 254), text_color=(3, 105, 161), border_color=(186, 230, 253), font_size=32)
    
    # 2. Main Title & Subtitle
    font_title = get_font(110, bold=True)
    draw.text((200, 280), "BoloBharo V2", font=font_title, fill=(15, 23, 42))
    
    font_sub = get_font(42, semibold=True)
    draw.text((200, 420), "Voice-First Frontline Healthcare Operating System", font=font_sub, fill=(30, 58, 138))
    font_desc = get_font(32)
    draw.text((200, 480), "Empowering 1,000,000+ ASHA workers with native multilingual clinical intelligence.", font=font_desc, fill=(71, 85, 105))
    
    # 3. Four Core Highlight Cards (2x2 Grid)
    cards = [
        ("100% Deterministic Extraction", "Zero clinical hallucinations on vital dosages, weights, or dates using strict grammar rules.", "🛡", (16, 185, 129)),
        ("23 Scheduled Indian Languages", "Native conversational speech recognition & synthesis via Sarvam AI with offline browser fallback.", "🇮🇳", (37, 99, 235)),
        ("HBNC Danger-Sign Escalation", "Instant triage for neonatal hypothermia, sepsis, and feeding failure with urgent referral routing.", "🚨", (239, 68, 68)),
        ("Universal Due Lists & ABDM", "Automated UIP immunization schedules (BCG, OPV, Penta) and HL7 FHIR R4 standard export.", "🏥", (139, 92, 246)),
    ]
    
    gw = 740
    gh = 210
    coords = [
        (200, 580), (980, 580),
        (200, 830), (980, 830)
    ]
    for (cx, cy), (t, d, ic, col) in zip(coords, cards):
        draw_feature_card(draw, cx, cy, gw, gh, ic, t, d, accent_color=col)
        
    # 4. Simulated ASHA Voice Console Showcase Card
    card_x, card_y, card_w, card_h = 200, 1100, 1520, 920
    draw.rounded_rectangle((card_x, card_y, card_x + card_w, card_y + card_h), radius=28, fill=(15, 23, 42), outline=(51, 65, 85), width=4)
    
    # Card Header
    draw.rounded_rectangle((card_x + 4, card_y + 4, card_x + card_w - 4, card_y + 80), radius=24, fill=(30, 41, 59))
    draw.rectangle((card_x + 4, card_y + 40, card_x + card_w - 4, card_y + 80), fill=(30, 41, 59))
    draw.text((card_x + 40, card_y + 22), "🎙 BoloBharo Voice Console · बोलो, भरो", font=get_font(32, bold=True), fill=(248, 250, 252))
    draw_pill_badge(draw, "🟢 LIVE ASHA SESSION", card_x + card_w - 420, card_y + 14, bg_color=(6, 78, 59), text_color=(52, 211, 153), border_color=(16, 185, 129), font_size=24)
    
    # Spoken Audio Transcript Box
    draw.rounded_rectangle((card_x + 40, card_y + 110, card_x + card_w - 40, card_y + 360), radius=20, fill=(30, 41, 59), outline=(71, 85, 105), width=2)
    draw.text((card_x + 70, card_y + 130), "🔊 Natural Spoken Input (Hindi / Code-Mixed):", font=get_font(26, semibold=True), fill=(148, 163, 184))
    sample_text = '"Maine aaj Kavya ke ghar jaakar bacche ki jaanch ki. Baccha 7 din ka hai, vajan 2.85 kg hai, doodh achhi tarah pee raha hai, koi piliya ya hypothermia nahi hai."'
    draw.text((card_x + 70, card_y + 175), sample_text, font=get_font(30), fill=(255, 255, 255))
    draw.text((card_x + 70, card_y + 245), 'English Translation: "Visited Kavya\'s house today. Baby is 7 days old, weight 2.85 kg, breastfeeding well, no jaundice or hypothermia."', font=get_font(24), fill=(203, 213, 225))
    draw.text((card_x + 70, card_y + 295), '⚡ Multi-turn Spoken Correction Supported: "Nahi, vajan 2.9 kg karo" -> Instant Undo & Replace', font=get_font(24, semibold=True), fill=(251, 191, 36))

    # Live Extracted Register Fields (Badges Grid)
    draw.text((card_x + 40, card_y + 390), "⚡ Deterministic Extracted Clinical Register Fields:", font=get_font(28, bold=True), fill=(226, 232, 240))
    pills = [
        ("👶 Postnatal Age: Day 7", (30, 58, 138), (147, 197, 253), (59, 130, 246)),
        ("⚖️ Weight: 2.85 kg", (6, 78, 59), (110, 231, 183), (16, 185, 129)),
        ("🍼 Breastfeeding: Normal", (19, 78, 74), (94, 234, 212), (20, 184, 166)),
        ("🌡 Temperature: Normal (No Hypothermia)", (88, 28, 135), (216, 180, 254), (168, 85, 247)),
        ("🟡 Jaundice: None", (120, 53, 15), (253, 230, 138), (245, 158, 11)),
        ("✅ Danger Signs: 0 (Low Risk)", (20, 83, 45), (134, 239, 172), (34, 197, 94)),
    ]
    px = card_x + 40
    py = card_y + 440
    for label, bg, fg, bd in pills:
        draw_pill_badge(draw, label, px, py, bg_color=bg, text_color=fg, border_color=bd, font_size=26)
        px += 470
        if px > card_x + card_w - 450:
            px = card_x + 40
            py += 80
            
    # Bottom Status Banner inside card
    draw.rounded_rectangle((card_x + 40, card_y + card_h - 130, card_x + card_w - 40, card_y + card_h - 40), radius=16, fill=(16, 185, 129))
    draw.text((card_x + 70, card_y + card_h - 96), "✓ Visit Record Verified · 100% Deterministic Match · Ready for ANM Sync & FHIR R4 Export", font=get_font(28, bold=True), fill=(255, 255, 255))
    
    out_path = os.path.join(ASSETS_DIR, "slide_1.png")
    img.save(out_path, quality=95)
    print("Slide 1 generated:", out_path)


# ==============================================================================
# SLIDE 2: The Frontline Burden: Paper vs. Patient Care (Title & Text.png)
# ==============================================================================
def make_slide_2():
    img = Image.open(TEMPLATE_TITLE_TEXT).convert("RGB")
    draw = clean_left_half(img)
    
    # 1. Badge
    draw_pill_badge(draw, "THE FRONTLINE OPERATIONAL CRISIS", 200, 180,
                    bg_color=(254, 226, 226), text_color=(185, 28, 28), border_color=(252, 165, 165), font_size=32)
    
    # 2. Title & Subtitle
    font_title = get_font(95, bold=True)
    draw.text((200, 280), "The Frontline Burden:\nPaper vs. Patient Care", font=font_title, fill=(15, 23, 42))
    
    font_sub = get_font(38)
    draw.text((200, 520), "India's 1M+ ASHA workers carry 40+ manual paper registers,", font=font_sub, fill=(51, 65, 85))
    draw.text((200, 570), "spending 4-5 hours every evening transcribing data rather than caring for mothers.", font=font_sub, fill=(71, 85, 105))
    
    # 3. Three Problem Cards
    problems = [
        ("40+ Physical Paper Registers", "Repetitive, manual transcription into registers (MCH, HBNC, Immunization) leads to extreme cognitive fatigue and field data loss.", "📋", (239, 68, 68)),
        ("Delayed High-Risk Escalation", "Critical neonatal danger signs (hypothermia, sepsis, feeding cessation) remain locked on paper for days before an ANM supervisor can review.", "⏳", (245, 158, 11)),
        ("Linguistic & Digital Barrier", "Health workers speak local dialects, yet government software enforces rigid English/Hindi keyboards, complex menus, and slow web forms.", "🗣", (139, 92, 246)),
    ]
    
    card_y = 660
    for title, desc, icon, col in problems:
        draw_feature_card(draw, 200, card_y, 1520, 220, icon, title, desc, accent_color=col, bg_color=(254, 242, 242))
        card_y += 260
        
    # 4. The BoloBharo Paradigm Shift Banner
    sol_y = card_y + 30
    draw.rounded_rectangle((200, sol_y, 1720, sol_y + 420), radius=28, fill=(240, 253, 250), outline=(94, 234, 212), width=4)
    draw.rounded_rectangle((200, sol_y, 220, sol_y + 420), radius=10, fill=(13, 148, 136))
    
    draw.text((250, sol_y + 40), "⚡ The BoloBharo Paradigm Shift: Speak Naturally, Fill Instantly", font=get_font(40, bold=True), fill=(15, 118, 110))
    desc_p = [
        "• ASHA talks naturally at the beneficiary's doorstep in her local mother tongue.",
        "• Deterministic grammar engine populates structured HBNC registers with 0% hallucination.",
        "• High-risk neonates are instantly flagged and dispatched to the ANM supervisor for hospital transfer.",
        "• Automatic generation of ABDM-compliant HL7 FHIR R4 bundles for national health exchange."
    ]
    dy = sol_y + 110
    for p in desc_p:
        draw.text((250, dy), p, font=get_font(30, semibold=True), fill=(19, 78, 74))
        dy += 65
        
    out_path = os.path.join(ASSETS_DIR, "slide_2.png")
    img.save(out_path, quality=95)
    print("Slide 2 generated:", out_path)


# ==============================================================================
# SLIDE 3: Multilingual Speech & Zero-Hallucination Pipeline (Title & Text.png)
# ==============================================================================
def make_slide_3():
    img = Image.open(TEMPLATE_TITLE_TEXT).convert("RGB")
    draw = clean_left_half(img)
    
    # 1. Badge
    draw_pill_badge(draw, "SPEECH RECOGNITION & CLINICAL EXTRACTION", 200, 180,
                    bg_color=(243, 232, 255), text_color=(107, 33, 168), border_color=(216, 180, 254), font_size=32)
    
    # 2. Title & Subtitle
    font_title = get_font(90, bold=True)
    draw.text((200, 280), "One Unified Multilingual\nVoice Intelligence Pipeline", font=font_title, fill=(15, 23, 42))
    
    font_sub = get_font(38)
    draw.text((200, 520), "Combining state-of-the-art Sarvam AI neural speech with deterministic clinical grammars.", font=font_sub, fill=(71, 85, 105))
    
    # 3. Three Tech Architecture Cards
    features = [
        ("23 Scheduled Indian Languages", "Native Sarvam STT (Saaras:v3) and neural TTS (Bulbul:v2) with intelligent offline browser speech fallback.", "🇮🇳", (37, 99, 235)),
        ("100% Deterministic Extraction", "Zero LLM hallucination risk. Clinical vitals, weights, and dates are resolved using verified regex & clinical grammars.", "🛡", (16, 185, 129)),
        ("Conversational State & Spoken Undo", "Supports multi-turn corrections ('Change weight to 2.85 kg') and session rollback without losing earlier fields.", "🔄", (245, 158, 11)),
    ]
    card_y = 620
    for title, desc, icon, col in features:
        draw_feature_card(draw, 200, card_y, 1520, 210, icon, title, desc, accent_color=col)
        card_y += 240
        
    # 4. Pipeline Diagram / Visual Flow Box
    box_y = card_y + 30
    draw.rounded_rectangle((200, box_y, 1720, box_y + 700), radius=28, fill=(15, 23, 42), outline=(51, 65, 85), width=4)
    
    draw.text((250, box_y + 40), "⚡ End-to-End Multilingual Clinical Pipeline Flow", font=get_font(36, bold=True), fill=(248, 250, 252))
    
    stages = [
        ("1. Audio Input", "Rural field speech in Hindi, Kannada, Tamil, etc.", (59, 130, 246)),
        ("2. Sarvam STT", "Fast streaming acoustic transcription", (168, 85, 247)),
        ("3. Normalizer", "Number words, dialect & confusable resolution", (236, 72, 153)),
        ("4. Clinical Grammar", "Deterministic entity extraction (0% hallucination)", (16, 185, 129)),
        ("5. HBNC Rules Engine", "Danger-sign escalation & WHO growth curve", (245, 158, 11)),
        ("6. FHIR R4 Exporter", "National ABDM standard health bundle", (14, 165, 233)),
    ]
    
    sy = box_y + 110
    for i, (st, sd, sc) in enumerate(stages):
        draw.rounded_rectangle((250, sy, 1670, sy + 80), radius=16, fill=(30, 41, 59), outline=sc, width=2)
        draw.rounded_rectangle((250, sy, 270, sy + 80), radius=8, fill=sc)
        draw.text((290, sy + 22), st, font=get_font(28, bold=True), fill=(255, 255, 255))
        draw.text((680, sy + 24), sd, font=get_font(24), fill=(203, 213, 225))
        sy += 95
        
    out_path = os.path.join(ASSETS_DIR, "slide_3.png")
    img.save(out_path, quality=95)
    print("Slide 3 generated:", out_path)


# ==============================================================================
# SLIDE 4: ANM Supervisor Dashboard & Live Triage (Title & Text.png)
# ==============================================================================
def make_slide_4():
    img = Image.open(TEMPLATE_TITLE_TEXT).convert("RGB")
    draw = clean_left_half(img)
    
    # 1. Badge
    draw_pill_badge(draw, "SUPERVISION & RISK STRATIFICATION", 200, 180,
                    bg_color=(254, 243, 199), text_color=(180, 83, 9), border_color=(253, 230, 138), font_size=32)
    
    # 2. Title & Subtitle
    font_title = get_font(90, bold=True)
    draw.text((200, 280), "ANM Supervisor Dashboard\n& Real-Time Triage", font=font_title, fill=(15, 23, 42))
    
    font_sub = get_font(38)
    draw.text((200, 520), "Closing the loop between rural doorstep visits and primary health center intervention.", font=font_sub, fill=(71, 85, 105))
    
    # 3. Key Capability Rows
    items = [
        ("🚨 Automated Danger-Sign Red Flags", "Hypothermia, severe jaundice, and chest indrawing immediately trigger supervisor alerts with ambulance referral pathways.", (239, 68, 68)),
        ("📊 100% Zero-Edit First Pass Rate", "Audited across 81 field visits in Kannada, Hindi, Tamil, Bengali, and English with zero manual data correction required.", (16, 185, 129)),
    ]
    iy = 620
    for t, d, c in items:
        draw_feature_card(draw, 200, iy, 1520, 180, t[:2], t[3:], d, accent_color=c)
        iy += 210
        
    # 4. Framed Window: ANM Dashboard Screenshot
    draw_framed_image(img, IMG_ANM_DASHBOARD, (200, 1070, 1520, 880), title="BoloBharo ANM Supervisor Console · Live Village Audit Log", dark_mode=True)
    
    # Bottom Note
    font_note = get_font(26, semibold=True)
    draw.text((220, 1980), "⚡ Live Feed: 79 visits recorded · 21 referrals dispatched · Multilingual: kn-IN (21), hi-IN (33), ta-IN (13), bn-IN (4), en-IN (8)", font=font_note, fill=(51, 65, 85))
    
    out_path = os.path.join(ASSETS_DIR, "slide_4.png")
    img.save(out_path, quality=95)
    print("Slide 4 generated:", out_path)


# ==============================================================================
# SLIDE 5: Beneficiary Intelligence & Family Graph (Title & Text.png)
# ==============================================================================
def make_slide_5():
    img = Image.open(TEMPLATE_TITLE_TEXT).convert("RGB")
    draw = clean_left_half(img)
    
    # 1. Badge
    draw_pill_badge(draw, "LONGITUDINAL COMMUNITY HEALTH", 200, 180,
                    bg_color=(236, 253, 245), text_color=(4, 120, 87), border_color=(167, 243, 208), font_size=32)
    
    # 2. Title & Subtitle
    font_title = get_font(90, bold=True)
    draw.text((200, 280), "Beneficiary Intelligence\n& Family Graph Resolution", font=font_title, fill=(15, 23, 42))
    
    font_sub = get_font(38)
    draw.text((200, 520), "Autonomous longitudinal health profiles linking mothers, newborns, and family relationships.", font=font_sub, fill=(71, 85, 105))
    
    # 3. Capabilities
    items = [
        ("🏡 Household & Relational Graph", "Resolves ambiguous village household names, mother-infant linkages, and past visit histories automatically.", (37, 99, 235)),
        ("💉 Universal Immunization Due Lists", "Automatically calculates national UIP immunization milestones (BCG, OPV-0, Pentavalent-1) based on birth date.", (16, 185, 129)),
    ]
    iy = 620
    for t, d, c in items:
        draw_feature_card(draw, 200, iy, 1520, 180, t[:2], t[3:], d, accent_color=c)
        iy += 210
        
    # 4. Embedded Visual: WHO Growth Standards Curve
    draw_framed_image(img, IMG_GROWTH_CURVE, (200, 1070, 1520, 880), title="WHO Postnatal Growth Standard Curve (0 to 28 Days) · Household HH-008", dark_mode=False)
    
    # Bottom Note
    font_note = get_font(26, semibold=True)
    draw.text((220, 1980), "📈 Real-Time Trajectory: Birth 2.7kg -> D3 2.6kg -> D7 2.85kg plotted against WHO 50th, 15th, and 3rd percentiles", font=font_note, fill=(51, 65, 85))
    
    out_path = os.path.join(ASSETS_DIR, "slide_5.png")
    img.save(out_path, quality=95)
    print("Slide 5 generated:", out_path)


# ==============================================================================
# SLIDE 6: National Health Stack: ABDM & FHIR R4 Standards (Title & Text.png)
# ==============================================================================
def make_slide_6():
    img = Image.open(TEMPLATE_TITLE_TEXT).convert("RGB")
    draw = clean_left_half(img)
    
    # 1. Badge
    draw_pill_badge(draw, "INTEROPERABILITY & OPEN STANDARDS", 200, 180,
                    bg_color=(239, 246, 255), text_color=(29, 78, 216), border_color=(191, 219, 254), font_size=32)
    
    # 2. Title & Subtitle
    font_title = get_font(90, bold=True)
    draw.text((200, 280), "National Health Stack:\nABDM & HL7 FHIR R4 Interop", font=font_title, fill=(15, 23, 42))
    
    font_sub = get_font(38)
    draw.text((200, 520), "Transforming spoken rural observations into standardized national health exchange records.", font=font_sub, fill=(71, 85, 105))
    
    # 3. Capabilities
    items = [
        ("📑 Native HL7 FHIR R4 Standard Bundles", "Spoken visits generate validated FHIR R4 resources: Patient, Encounter, Observation, ServiceRequest, and Bundle.", (16, 185, 129)),
        ("⚡ Offline-First SQLite WAL Synchronization", "Engineered for zero-connectivity rural PHCs. Records persist locally and sync securely when network is available.", (245, 158, 11)),
    ]
    iy = 620
    for t, d, c in items:
        draw_feature_card(draw, 200, iy, 1520, 180, t[:2], t[3:], d, accent_color=c)
        iy += 210
        
    # 4. Embedded Visual: FHIR R4 JSON Screen
    draw_framed_image(img, IMG_FHIR_JSON, (200, 1070, 1520, 880), title="HL7 FHIR R4 ServiceRequest (REF-92687455) · ABDM Health Information Exchange", dark_mode=True)
    
    # Bottom Note
    font_note = get_font(26, semibold=True)
    draw.text((220, 1980), "🔒 ABDM-Compliant: Conforms to NRCES National Digital Health Mission FHIR StructureDefinitions", font=font_note, fill=(51, 65, 85))
    
    out_path = os.path.join(ASSETS_DIR, "slide_6.png")
    img.save(out_path, quality=95)
    print("Slide 6 generated:", out_path)


# ==============================================================================
# SLIDE 7: Field Validation & Impact Metrics (Metrics.png)
# ==============================================================================
def make_slide_7():
    img = Image.open(TEMPLATE_METRICS).convert("RGB")
    draw = ImageDraw.Draw(img)
    
    # Clean top banner title area (y: 100 to 880, x: 100 to 2500)
    draw.rectangle((100, 100, 2500, 880), fill=(246, 255, 188))
    
    # 1. Badge
    draw_pill_badge(draw, "VALIDATED CLINICAL IMPACT & PERFORMANCE", 200, 180,
                    bg_color=(220, 252, 231), text_color=(21, 128, 61), border_color=(187, 247, 208), font_size=32)
    
    # 2. Title & Subtitle in top banner
    font_title = get_font(105, bold=True)
    draw.text((200, 280), "Proven Frontline Metrics\n& Clinical Performance", font=font_title, fill=(20, 83, 45))
    
    font_sub = get_font(42)
    draw.text((200, 530), "Evaluated across 81 community encounters in 5 pilot districts with zero clinical hallucinations.", font=font_sub, fill=(22, 101, 52))
    
    # Clean bottom area (y: 920 to 2160)
    draw.rectangle((0, 920, 3840, 2160), fill=(255, 255, 255))
    
    # 3. Three Large Stat Cards
    stat_cards = [
        ("100%", "Zero-Hallucination Rate", "Deterministic grammar extraction guarantees safety. 0% hallucination on clinical vitals, dosages, and danger signs.", (16, 185, 129), (240, 253, 244)),
        ("23", "Scheduled Indian Languages", "Hindi, Kannada, Tamil, Bengali, Telugu, Marathi + all 23 official languages with native Sarvam STT/TTS.", (37, 99, 235), (239, 246, 255)),
        ("< 800ms", "Voice Turnaround Latency", "Sub-second conversational turnaround with SQLite WAL streaming and edge browser speech fallback.", (139, 92, 246), (245, 243, 255)),
    ]
    
    sw = 1080
    sh = 460
    coords = [200, 1380, 2560]
    for x, (val, label, desc, col, bg) in zip(coords, stat_cards):
        draw.rounded_rectangle((x, 990, x + sw, 990 + sh), radius=28, fill=bg, outline=(226, 232, 240), width=4)
        draw.rounded_rectangle((x, 990, x + sw, 1010), radius=10, fill=col)
        
        # Big Stat Value
        font_stat = get_font(135, bold=True)
        draw.text((x + 40, 1030), val, font=font_stat, fill=col)
        
        # Stat Label
        font_lbl = get_font(44, bold=True)
        draw.text((x + 40, 1200), label, font=font_lbl, fill=(15, 23, 42))
        
        # Stat Desc
        font_d = get_font(30)
        words = desc.split(" ")
        lines = []
        cur = []
        for w in words:
            if font_d.getbbox(" ".join(cur + [w]))[2] > sw - 80:
                lines.append(" ".join(cur))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            lines.append(" ".join(cur))
        ly = 1270
        for l in lines[:3]:
            draw.text((x + 40, ly), l, font=font_d, fill=(71, 85, 105))
            ly += 42
            
    # 4. Bottom Side-by-Side Visual Evidence Windows
    draw_framed_image(img, IMG_GROWTH_CURVE, (200, 1500, 1680, 600), title="Evidence A: Autonomous Postnatal WHO Growth Curve Tracking", dark_mode=False)
    draw_framed_image(img, IMG_FHIR_JSON, (1960, 1500, 1680, 600), title="Evidence B: Live ABDM HL7 FHIR R4 ServiceRequest Data Exchange", dark_mode=True)
    
    out_path = os.path.join(ASSETS_DIR, "slide_7.png")
    img.save(out_path, quality=95)
    print("Slide 7 generated:", out_path)


# ==============================================================================
# SLIDE 8: Live Demonstration, Roadmap & Q&A (Questions_.png)
# ==============================================================================
def make_slide_8():
    img = Image.open(TEMPLATE_QUESTIONS).convert("RGB")
    draw = ImageDraw.Draw(img)
    
    # Wipe the central circle area (center ~2070, 1080)
    draw.ellipse((800, 180, 3100, 1980), fill=(255, 255, 255))
    
    # 1. Badge in center top
    draw_pill_badge(draw, "LIVE INTERACTIVE EXPERIENCE & DEMO", 1520, 320,
                    bg_color=(238, 242, 255), text_color=(67, 56, 202), border_color=(199, 210, 254), font_size=32)
    
    # 2. Main Title & Subtitle
    font_title = get_font(105, bold=True)
    t = "Questions & Live Demonstration"
    t_bbox = font_title.getbbox(t)
    draw.text((1950 - (t_bbox[2] - t_bbox[0]) // 2, 420), t, font=font_title, fill=(30, 27, 75))
    
    font_tag = get_font(44, bold=True)
    tag = "Every Voice. Every Visit. Every Life Saved."
    tag_bbox = font_tag.getbbox(tag)
    draw.text((1950 - (tag_bbox[2] - tag_bbox[0]) // 2, 550), tag, font=font_tag, fill=(79, 70, 229))
    
    # 3. Four Interactive System Portals in 2x2 Grid inside the circle
    portals = [
        ("🎙 ASHA Voice Console", "http://localhost:8000/", "Real-time multilingual voice recording, multi-turn correction & HBNC checklists.", (37, 99, 235)),
        ("🏥 ANM Supervisor Portal", "http://localhost:8000/anm", "Live village visit audit feed, urgent referral dispatch & risk stratification.", (16, 185, 129)),
        ("⚡ Multilingual Voice Sampler", "http://localhost:8000/intro", "Interactive audition of 23 scheduled Indian languages with Sarvam neural voices.", (139, 92, 246)),
        ("📑 ABDM HL7 FHIR R4 Gateway", "http://localhost:8000/api/v1/fhir/Bundle", "Standard FHIR R4 JSON models (Patient, Encounter, Observation, ServiceRequest).", (245, 158, 11)),
    ]
    
    pw = 960
    ph = 250
    p_coords = [
        (1000, 680), (1980, 680),
        (1000, 960), (1980, 960)
    ]
    for (px, py), (name, url, desc, col) in zip(p_coords, portals):
        draw.rounded_rectangle((px, py, px + pw, py + ph), radius=22, fill=(248, 250, 252), outline=(226, 232, 240), width=3)
        draw.rounded_rectangle((px, py, px + 14, py + ph), radius=10, fill=col)
        
        # Name
        draw.text((px + 36, py + 26), name, font=get_font(36, bold=True), fill=(15, 23, 42))
        
        # URL Badge
        draw_pill_badge(draw, url, px + 36, py + 80, bg_color=(241, 245, 249), text_color=col, border_color=(203, 213, 225), font_size=24)
        
        # Desc
        draw.text((px + 36, py + 160), desc, font=get_font(26), fill=(71, 85, 105))
        
    # 4. Production Roadmap & Team Banner at bottom of circle
    rm_y = 1270
    draw.rounded_rectangle((1000, rm_y, 2940, rm_y + 360), radius=24, fill=(240, 253, 250), outline=(94, 234, 212), width=3)
    draw.text((1040, rm_y + 30), "🚀 Next Steps: Production Roadmap & Scaling", font=get_font(36, bold=True), fill=(15, 118, 110))
    
    roadmap_items = [
        ("Phase 1: Field Pilot", "500 ASHA workers across Karnataka & Uttar Pradesh primary health centers.", (13, 148, 136)),
        ("Phase 2: Edge Neural Models", "Quantized offline Whisper & acoustic models running on $80 Android devices.", (13, 148, 136)),
        ("Phase 3: ABDM Certification", "Full M1, M2, M3 certification with National Health Authority Sandbox.", (13, 148, 136)),
    ]
    rx = 1040
    for r_title, r_desc, r_col in roadmap_items:
        draw.rounded_rectangle((rx, rm_y + 90, rx + 580, rm_y + 240), radius=16, fill=(255, 255, 255), outline=(204, 251, 241), width=2)
        draw.text((rx + 24, rm_y + 115), r_title, font=get_font(28, bold=True), fill=(15, 23, 42))
        words = r_desc.split(" ")
        l1 = " ".join(words[:6])
        l2 = " ".join(words[6:])
        draw.text((rx + 24, rm_y + 160), l1, font=get_font(24), fill=(71, 85, 105))
        if l2:
            draw.text((rx + 24, rm_y + 195), l2, font=get_font(24), fill=(71, 85, 105))
        rx += 630
        
    # Hackathon Footer
    draw.text((1950 - 320, rm_y + 285), "🏆 Wispr Flow Hackathon 2026 · BoloBharo Engineering Team", font=get_font(28, semibold=True), fill=(15, 118, 110))
    
    out_path = os.path.join(ASSETS_DIR, "slide_8.png")
    img.save(out_path, quality=95)
    print("Slide 8 generated:", out_path)


def main():
    print("Starting generation of 8 4K presentation slides...")
    make_slide_1()
    make_slide_2()
    make_slide_3()
    make_slide_4()
    make_slide_5()
    make_slide_6()
    make_slide_7()
    make_slide_8()
    print("All 8 slides successfully generated!")

if __name__ == "__main__":
    main()
