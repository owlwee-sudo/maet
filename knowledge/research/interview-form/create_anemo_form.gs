/**
 * Anemo – Air Pollution Interview Form (แบบสอบถามเรื่องฝุ่น PM2.5 และมลพิษทางอากาศ)
 * How to use:
 *  1. Go to https://script.google.com  -> New project
 *  2. Delete everything, paste this whole file, click Save
 *  3. Click Run (function: createAnemoForm) -> allow permissions
 *  4. Open View -> Logs (Execution log): copy the "Share link" and send it out
 */
function createAnemoForm() {
  var form = FormApp.create('Anemo: ฝุ่นและมลพิษทางอากาศกระทบคุณอย่างไร? / How does air pollution affect you?');
  form.setDescription(
    'เราคือทีม Anemo นักเรียนที่เข้าร่วม Elemental Hackathon หัวข้อ "ลม" ' +
    'เราอยากเข้าใจว่าฝุ่น PM2.5 และควันจากการเผาส่งผลต่อชีวิตคุณอย่างไร ใช้เวลาไม่เกิน 5 นาที ' +
    'ไม่ต้องใส่ชื่อ คำตอบใช้เพื่อการศึกษาเท่านั้น\n\n' +
    'We are team Anemo (Elemental Hackathon, Wind track). We want to understand how PM2.5 and burning smoke ' +
    'affect your life. Takes under 5 minutes. Anonymous; answers are only used for our project.'
  );
  form.setProgressBar(true);

  // 1. Role
  form.addMultipleChoiceItem()
    .setTitle('1. คุณคือ... / You are a...')
    .setChoiceValues(['นักเรียน / Student', 'ผู้ปกครอง / Parent', 'ครู หรือบุคลากรในโรงเรียน / Teacher or school staff'])
    .showOtherOption(true)
    .setRequired(true);

  // 2. Location
  form.addTextItem()
    .setTitle('2. คุณอาศัยอยู่จังหวัดอะไร? / Which province do you live in?')
    .setRequired(true);

  // 3. Impact frequency
  form.addScaleItem()
    .setTitle('3. ช่วงฤดูฝุ่นที่ผ่านมา ฝุ่นหรือควันกระทบชีวิตประจำวันคุณบ่อยแค่ไหน? / Last smog season, how often did dust or smoke affect your daily life?')
    .setBounds(1, 5)
    .setLabels('ไม่เลย / Never', 'แทบทุกวัน / Almost every day')
    .setRequired(true);

  // 4. Effects
  form.addCheckboxItem()
    .setTitle('4. คุณเจอผลกระทบอะไรบ้าง? (เลือกได้หลายข้อ) / What effects did you experience? (choose all that apply)')
    .setChoiceValues([
      'ไอ เจ็บคอ คัดจมูก / Cough, sore throat, stuffy nose',
      'แสบตา ระคายเคืองผิว / Itchy eyes or skin',
      'ปวดหัว เหนื่อยง่าย / Headache, tiredness',
      'โรงเรียนปิดหรือเรียนออนไลน์ / School closed or moved online',
      'งดกิจกรรมกลางแจ้ง กีฬา / Outdoor activities or sports cancelled',
      'ต้องซื้อหน้ากากหรือเครื่องฟอกอากาศ / Had to buy masks or an air purifier',
      'ไม่ได้รับผลกระทบ / Not affected'
    ])
    .showOtherOption(true)
    .setRequired(true);

  // 5. How they check air quality
  form.addCheckboxItem()
    .setTitle('5. ปกติคุณเช็คค่าฝุ่นจากที่ไหน? (เลือกได้หลายข้อ) / Where do you usually check air quality? (choose all that apply)')
    .setChoiceValues([
      'แอป เช่น AirVisual / IQAir, Air4Thai / An app like AirVisual or Air4Thai',
      'ข่าว ทีวี / News, TV',
      'โซเชียลมีเดีย (Facebook, TikTok, X) / Social media',
      'LINE (กลุ่ม หรือ Official Account) / LINE groups or official accounts',
      'ประกาศจากโรงเรียน / School announcements',
      'ดูท้องฟ้าเอา / I just look at the sky',
      'ไม่เคยเช็ค / I never check'
    ])
    .showOtherOption(true)
    .setRequired(true);

  // 6. School closure notice
  form.addMultipleChoiceItem()
    .setTitle('6. เวลาโรงเรียนปิดหรือเปลี่ยนแผนเพราะฝุ่น คุณรู้ล่วงหน้านานแค่ไหน? / When school closed or changed plans because of PM2.5, how much notice did you get?')
    .setChoiceValues([
      'รู้ตั้งแต่วันก่อนหน้า / The day before',
      'รู้ตอนเช้าวันนั้น / That morning',
      'รู้ตอนไปถึงโรงเรียนแล้ว / Only after arriving at school',
      'โรงเรียนไม่เคยปิดเพราะฝุ่น / My school never closed for PM2.5',
      'ไม่แน่ใจ / Not sure'
    ])
    .setRequired(true);

  // 7. Actions on bad days
  form.addCheckboxItem()
    .setTitle('7. วันที่ฝุ่นเยอะ คุณทำอะไรบ้าง? (เลือกได้หลายข้อ) / What do you do on bad air days? (choose all that apply)')
    .setChoiceValues([
      'ใส่หน้ากาก N95 / KN95 / Wear an N95 / KN95 mask',
      'ใส่หน้ากากอนามัยธรรมดา / Wear a regular surgical mask',
      'อยู่ในบ้านหรือในห้อง / Stay indoors',
      'เปิดเครื่องฟอกอากาศ / Use an air purifier',
      'ไม่ได้ทำอะไรเป็นพิเศษ / Nothing special'
    ])
    .showOtherOption(true)
    .setRequired(true);

  // 8. Open burning
  form.addMultipleChoiceItem()
    .setTitle('8. คุณเห็นการเผา (ขยะ ใบไม้ ไร่นา) ใกล้บ้านหรือโรงเรียนบ่อยแค่ไหน? / How often do you see open burning (trash, leaves, farm fields) near your home or school?')
    .setChoiceValues([
      'แทบทุกวัน / Almost every day',
      'สัปดาห์ละครั้งสองครั้ง / Once or twice a week',
      'นานๆ ครั้ง / Rarely',
      'ไม่เคยเห็น / Never'
    ])
    .setRequired(true);

  // 9. Willingness to report
  form.addScaleItem()
    .setTitle('9. ถ้ามีวิธีง่ายๆ (เช่น ถ่ายรูปส่งใน LINE) คุณอยากแจ้งเมื่อเห็นการเผาไหม? / If it were easy (e.g. send a photo on LINE), would you report burning you see?')
    .setBounds(1, 5)
    .setLabels('ไม่อยากเลย / Not at all', 'อยากมาก / Definitely')
    .setRequired(true);

  // 10. Biggest frustration
  form.addParagraphTextItem()
    .setTitle('10. เรื่องฝุ่น อะไรทำให้คุณหงุดหงิดหรือลำบากที่สุด? / What is the most frustrating or difficult thing about air pollution for you?')
    .setRequired(true);

  // 11. Idea preference
  form.addCheckboxItem()
    .setTitle('11. ถ้ามีสิ่งเหล่านี้ อันไหนช่วยคุณได้มากที่สุด? (เลือกได้ไม่เกิน 2 ข้อ) / Which of these would help you most? (pick up to 2)')
    .setChoiceValues([
      'LINE bot แจ้งเตือนค่าฝุ่นที่โรงเรียนของฉัน และแจ้งเมื่อโรงเรียนจะปิด / A LINE bot that alerts me about PM2.5 at my school and school closures',
      'แผนที่ให้คนช่วยกันแจ้งจุดที่มีการเผา / A map where people report burning spots',
      'แนะนำเส้นทางเดินทางที่ฝุ่นน้อย / Suggested cleaner-air routes to travel',
      'เครื่องวัดฝุ่นราคาถูกที่ทำเองได้สำหรับห้องเรียน / A cheap DIY dust sensor for classrooms',
      'สื่ออธิบายง่ายๆ ว่าฝุ่นมาจากไหน และทำไมโรงเรียนต้องปิด / Simple explainers on where the dust comes from and why schools close'
    ])
    .showOtherOption(true)
    .setValidation(FormApp.createCheckboxValidation().requireSelectAtMost(2).build())
    .setRequired(true);

  // 12. Magic wand
  form.addParagraphTextItem()
    .setTitle('12. ถ้าแก้ปัญหาฝุ่นได้ 1 อย่าง คุณอยากแก้อะไร? / If you could fix one thing about air pollution, what would it be?')
    .setRequired(false);

  // 13. Follow-up
  form.addTextItem()
    .setTitle('13. (ไม่บังคับ) ยินดีให้ทีมเราคุยต่อสั้นๆ ไหม? ทิ้ง LINE ID หรืออีเมลไว้ได้ / (Optional) Happy to chat with us briefly? Leave a LINE ID or email')
    .setRequired(false);

  form.setConfirmationMessage('ขอบคุณมาก! คำตอบของคุณช่วยทีม Anemo ได้เยอะเลย 🙏 / Thank you so much! Your answers really help team Anemo.');

  Logger.log('Share link (send this out): ' + form.getPublishedUrl());
  Logger.log('Edit link (for your team): ' + form.getEditUrl());
}
