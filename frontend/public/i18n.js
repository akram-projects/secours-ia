// Les trois colonnes suivent l'ordre du sélecteur. Les fiches et les saisies
// restent toujours dans leur langue d'origine.
export const languages = {fr: 'Français', ar: 'العربية', ary: 'الدارجة المغربية'};

// Descriptions fictives reconnues par le classificateur de démonstration.
export const examples = {
  fr: {
    bleeding: 'Un adulte saigne abondamment du bras',
    cardiac_arrest: 'Un adulte ne respire plus',
    choking: 'Un adulte s’étouffe',
  },
  ar: {
    bleeding: 'نزيف شديد عند شخص بالغ',
    cardiac_arrest: 'شخص بالغ لا يستجيب ولا يتنفس',
    choking: 'شخص بالغ يختنق',
  },
  ary: {
    bleeding: 'واحد راشد كينزف بزاف',
    cardiac_arrest: 'واحد راشد ما كيردش وما كيتنفسش',
    choking: 'واحد راشد كيختنق',
  },
};

// Le même nœud « breathing » a des sens différents selon la fiche.
const observations = {
  bleeding_adult_simple: {
    object: {yes: 'noObject', no: 'embeddedObject'},
  },
  cardiac_arrest_adult_simple: {
    response: {yes: 'unresponsive', no: 'responsive'},
    breathing: {yes: 'abnormalBreathing', no: 'normalBreathing'},
  },
};

export function answerLabel(record, action, t) {
  const label = observations[record?.protocol_id]?.[record?.node_id]?.[action];
  return t[label || action];
}

// Conserver la réponse brute si la question manque ou si son sens n'a pas
// été vérifié pour la version enregistrée dans le bilan.
export function observationLabel(observation, t) {
  if (!observation.question || observation.protocol_version !== '0.2.1-demo') return t[observation.answer];
  return answerLabel(observation, observation.answer, t);
}

const labels = {
  language: ['Langue de l’interface', 'لغة الواجهة', 'اللغة ديال الواجهة'],
  conversation: ['Conversation', 'المحادثة', 'المحادثة'],
  useLanguage: ['Pour cette session, écrivez ou parlez dans cette langue', 'اكتب أو تحدث في هذه الجلسة باللغة التالية', 'فهاد الجلسة كتب ولا هضر بهاد اللغة'],
  nextLanguage: ['La nouvelle langue du parcours s’appliquera à la prochaine session.', 'ستُستخدم اللغة المختارة للمسار في الجلسة المقبلة.', 'اللغة اللي ختاريتي غادي تخدم فالجلسة الجاية.'],
  demo: ['Démo', 'تجربة', 'تجربة'],
  newSession: ['Nouvelle session', 'جلسة جديدة', 'جلسة جديدة'],
  resetTitle: ['Commencer une nouvelle simulation ?', 'هل تريد بدء محاكاة جديدة؟', 'واش تبدا تجربة جديدة؟'],
  resetConfirm: ['Nouvelle simulation', 'محاكاة جديدة', 'تجربة جديدة'],
  eraseDraft: ['Les brouillons seront supprimés.', 'ستُحذف المسودات.', 'المسودات غادي يتمسحو.'],
  stopVoice: ['Lecture et dictée arrêtées. La reprise est manuelle.', 'توقفت القراءة والإملاء. الاستئناف يدوي.', 'القراية والتسجيل توقفو. إلا بغيتي تعاود، شعلهم من جديد.'],
  erasePlace: ['Le lieu enregistré sera supprimé.', 'سيُحذف الموقع المحفوظ.', 'البلاصة المسجّلة غادي تتمسح.'],
  erasePossiblePlace: ['Tout lieu déjà enregistré sera supprimé.', 'سيُحذف أي موقع محفوظ سابقاً.', 'أي بلاصة تسجلات غادي تتمسح.'],
  eraseReport: ['Le bilan actuel sera supprimé.', 'سيُحذف التقرير الحالي.', 'التقرير الحالي غادي يتمسح.'],
  change: ['La situation a changé', 'تغيّر الوضع', 'الحالة تبدلات'],
  dial: ['SAMU 141 (Maroc) · Ouvrir le composeur', 'افتح لوحة الاتصال برقم 141 للإسعاف الطبي بالمغرب', 'حل لوحة الاتصال بالرقم 141 ديال الإسعاف فالمغرب'],
  dialHint: ['Numéro réel. Suspend le guidage et ouvre le composeur. À réserver aux urgences.', 'رقم حقيقي للطوارئ فقط. يتوقف التوجيه وتفتح لوحة الاتصال.', 'رقم حقيقي غير للطوارئ. التوجيه كيوقف وكتحل لوحة الاتصال.'],
  realNumber: ['Maroc · N° réel', 'المغرب · رقم حقيقي', 'المغرب · رقم حقيقي'],
  dialHelp: ['Si le composeur ne s’ouvre pas, composez le 141 sur un téléphone (SAMU Maroc). N’appelez pas pour un exercice.', 'إذا لم تفتح لوحة الاتصال، اطلب الرقم 141 على الهاتف للإسعاف الطبي بالمغرب. لا تتصل للتدريب.', 'إلا ما تحلاتش لوحة الاتصال، ركّب 141 فالتليفون للإسعاف فالمغرب. ما تعيطش غير باش تجرّب.'],
  unvalidated: ['Consignes non validées médicalement.', 'التعليمات غير معتمدة طبياً.', 'التعليمات مازال ما تصادقش عليها طبياً.'],
  about: ['À propos de SecoursIA', 'حول SecoursIA', 'على SecoursIA'],
  aboutDemo: ['Exercice de premiers secours sur adulte. Le bouton SAMU ouvre le composeur avec un numéro réel. Vous décidez de lancer l’appel.', 'محاكاة إسعافات أولية لشخص بالغ. زر SAMU يفتح لوحة الاتصال برقم حقيقي. أنت تقرر إجراء المكالمة.', 'تدريب على الإسعافات الأولية لشي واحد بالغ. زر SAMU كيحل لوحة الاتصال برقم حقيقي. نتا اللي كتقرر واش تعيط.'],
  morocco: ['Maroc', 'المغرب', 'المغرب'],
  source: ['Source officielle Sehati', 'المصدر الرسمي صحتي', 'المصدر الرسمي صحتي'],
  protocol: ['Protocole', 'البروتوكول', 'البروتوكول'],
  version: ['Version', 'الإصدار', 'النسخة'],
  step: ['Étape', 'الخطوة', 'المرحلة'],
  you: ['Vous', 'أنت', 'نتا'],
  synced: ['Session synchronisée. Vérifiez l’étape affichée avant de répondre.', 'تمت مزامنة الجلسة. راجع الخطوة المعروضة قبل الإجابة.', 'الجلسة تحدّثات. تأكّد من المرحلة اللي باينة قبل ما تجاوب.'],
  simulationOnly: ['Simulation uniquement', 'للمحاكاة فقط', 'غير للتجربة'],
  demoHelp: ['Le bouton SAMU ouvre un numéro réel. Pour cet exercice, utilisez les choix de relais ci-dessous.', 'زر SAMU يفتح رقماً حقيقياً. للتدريب، استخدم خيارات تسليم المهمة أدناه.', 'زر SAMU كيفتح رقم حقيقي. باش تجرّب، استعمل الاختيارات ديال التكفل اللي لتحت.'],
  welcome: ['Que se passe-t-il ?', 'ماذا يحدث؟', 'شنو واقع؟'],
  relay: ['Relais professionnel', 'تولّي المختصين للمساعدة', 'التكفل ديال المختصين'],
  relayShort: ['Relais', 'تسليم المهمة', 'التكفل'],
  relayOptions: ['Relais professionnel ou fin de l’assistance', 'تولّي المختصين أو إنهاء المساعدة', 'التكفل ديال المختصين ولا نهاية المساعدة'],
  noObject: ['Aucun objet fiché dans la plaie', 'لا يوجد جسم مغروس في الجرح', 'ما كاين حتى شي حاجة مغروسة فالجرح'],
  embeddedObject: ['Un objet est fiché dans la plaie', 'يوجد جسم مغروس في الجرح', 'كاينة شي حاجة مغروسة فالجرح'],
  unresponsive: ['Elle ne réagit pas', 'لا يستجيب', 'ما كيردش'],
  responsive: ['Elle réagit', 'يستجيب', 'كيردّ'],
  abnormalBreathing: ['Respiration absente ou anormale', 'لا يتنفس أو تنفسه غير طبيعي', 'ما كيتنفسش ولا النفس ديالو ماشي عادي'],
  normalBreathing: ['Elle respire normalement', 'يتنفس بشكل طبيعي', 'كيتنفس عادي'],
  yes: ['Oui', 'نعم', 'إيه'],
  no: ['Non', 'لا', 'لا'],
  unknown: ['Je ne sais pas', 'لا أعرف', 'ما عرفتش'],
  next: ['Suite', 'التالي', 'كمّل'],
  confirm: ['Confirmer', 'تأكيد', 'أكّد'],
  reject: ['Corriger', 'تصحيح', 'صحّح'],
  resume: ['Reprendre sans guidage professionnel', 'استئناف دون توجيه مختص', 'كمّل إلا ما كاينش مختص كيوجّهك'],
  operator: ['Un opérateur me guide', 'يوجّهني موظف الطوارئ عبر الهاتف', 'موظف ديال الطوارئ كيوجّهني فالتليفون'],
  on_site: ['Les secours sont sur place', 'وصل المسعفون إلى المكان', 'الإسعاف وصل لبلاصة الحادث'],
  close: ['Terminer', 'إنهاء', 'سالي'],
  closeConfirm: ['Confirmer la clôture', 'تأكيد الإنهاء', 'أكّد نهاية الجلسة'],
  closeCancel: ['Annuler la clôture', 'إلغاء الإنهاء', 'تراجع على نهاية الجلسة'],
  gestureSaved: ['Geste déclaré dans le bilan.', 'تم تسجيل الإجراء في التقرير.', 'تسجّل الإجراء فالتقرير.'],
  gestureUncertain: ['Enregistrement non confirmé. Vérifiez le bilan.', 'لم يتأكد الحفظ. راجع التقرير.', 'ما تأكّدش الحفظ. راجع التقرير.'],
  gestureConfirm: ['Je confirme avoir effectué ce geste', 'أؤكد أنني نفذت هذا الإجراء', 'كنأكّد أنني درت هاد الإجراء'],
  gestureCancel: ['Annuler la déclaration', 'إلغاء التصريح', 'لغي التصريح'],
  gesture: ['Déclarer ce geste dans le bilan', 'تسجيل هذا الإجراء في التقرير', 'سجّل هاد الإجراء فالتقرير'],
  interrupts: ['Un nouveau message interrompt cette étape.', 'تؤدي رسالة جديدة إلى قطع هذه الخطوة.', 'أي رسالة جديدة غادي توقف هاد المرحلة.'],
  message: ['Message', 'رسالة', 'رسالة'],
  describe: ['Décrivez la situation…', 'صِف الوضع…', 'وصف لينا الحالة…'],
  reportChange: ['Signaler un changement…', 'أبلغ عن تغيّر…', 'خبرنا إلا تبدلات الحالة…'],
  answer: ['Votre réponse…', 'إجابتك…', 'الجواب ديالك…'],
  send: ['Envoyer', 'إرسال', 'صيفط'],
  cloud: ['Vos messages sont envoyés à Groq.', 'تُرسل رسائلك إلى Groq.', 'الرسائل ديالك كيتصيفطو لـ Groq.'],
  privacy: ['Ne saisissez aucune donnée personnelle.', 'لا تدخل أي بيانات شخصية.', 'ما تدخل حتى معلومة شخصية.'],
  example: ['3 exemples de simulation', '٣ أمثلة للمحاكاة', '٣ أمثلة للتجربة'],
  history: ['Réponses précédentes', 'الإجابات السابقة', 'الأجوبة اللي فاتت'],
  retry: ['Réessayer', 'إعادة المحاولة', 'عاود جرّب'],
  connecting: ['Connexion…', 'جارٍ الاتصال…', 'كنتّاصلو…'],
  processing: ['Traitement…', 'جارٍ المعالجة…', 'كنعالجو الجواب…'],
  syncing: ['Guidage suspendu. Synchronisation…', 'التوجيه متوقف. جارٍ المزامنة…', 'التوجيه واقف. كنحدّثو الجلسة…'],
  locationPanel: ['Lieu de l’incident', 'موقع الحادث', 'بلاصة الحادث'],
  reportPanel: ['Bilan pour les secours', 'تقرير للمسعفين', 'التقرير للإسعاف'],
  updating: ['Mise à jour du bilan…', 'جارٍ تحديث التقرير…', 'كنحدّثو التقرير…'],

  checking: ['Vérification du lieu…', 'جارٍ التحقق من الموقع…', 'كنتأكدو من البلاصة…'],
  placeError: ['Lieu enregistré indisponible.', 'الموقع المسجل غير متاح.', 'البلاصة المسجّلة ما متوفراش.'],
  reread: ['Relire le lieu', 'إعادة تحميل الموقع', 'عاود حمّل البلاصة'],
  lastPlace: ['Dernier lieu confirmé', 'آخر موقع مؤكد', 'آخر بلاصة مؤكدة'],
  unknownPlace: ['Lieu inconnu', 'الموقع غير معروف', 'البلاصة ما معروفةش'],
  editPlace: ['Modifier le lieu', 'تعديل الموقع', 'بدّل البلاصة'],
  draftPlace: ['Lieu à confirmer', 'موقع بانتظار التأكيد', 'أكّد البلاصة'],
  gpsHint: ['Facultatif. Le GPS indique votre position réelle. Pour la démo, utilisez un repère fictif.', 'اختياري. يحدد GPS موقعك الحقيقي. استخدم مَعلماً وهمياً للتجربة.', 'اختياري. GPS كيبين بلاصتك الحقيقية. فالتجربة استعمل شي علامة خيالية.'],
  cancelGps: ['Annuler la recherche GPS', 'إلغاء البحث بمحدد الموقع', 'حبس البحث ديال GPS'],
  gps: ['Obtenir ma position GPS', 'تحديد موقعي عبر GPS', 'حدّد بلاصتي بـ GPS'],
  removeGps: ['Retirer le GPS', 'إزالة إحداثيات GPS', 'حيّد إحداثيات GPS'],
  locating: ['Recherche de la position…', 'جارٍ تحديد الموقع…', 'كنقلبو على البلاصة…'],
  address: ['Adresse', 'العنوان', 'العنوان'],
  landmark: ['Repère', 'مَعلم قريب', 'علامة قريبة'],
  latitude: ['Latitude', 'خط العرض', 'خط العرض'],
  longitude: ['Longitude', 'خط الطول', 'خط الطول'],
  accuracy: ['Précision GPS', 'دقة GPS', 'الدقة ديال GPS'],
  metres: ['m', 'م', 'م'],
  replacePlace: ['La confirmation remplace le lieu enregistré par les informations ci-dessus.', 'سيستبدل التأكيد الموقع المسجل بالمعلومات أعلاه.', 'ملي تأكّد غادي تبدل البلاصة المسجّلة بهاد المعلومات.'],
  onlyConfirmed: ['Seul le lieu confirmé sera enregistré dans cette session.', 'لن يُحفظ في هذه الجلسة إلا الموقع المؤكد.', 'غير البلاصة اللي أكّدتي غادي تسجّل فهاد الجلسة.'],
  saving: ['Enregistrement…', 'جارٍ الحفظ…', 'كنسجلو…'],
  savePlace: ['Confirmer le lieu', 'تأكيد الموقع', 'أكّد البلاصة'],
  cancel: ['Annuler', 'إلغاء', 'لغي'],

  session: ['Session', 'الجلسة', 'الجلسة'],
  active: ['active', 'نشطة', 'خدامة'],
  paused: ['suspendue', 'معلّقة', 'واقفة'],
  closed: ['clôturée', 'منتهية', 'سالات'],
  revision: ['Révision', 'المراجعة', 'المراجعة'],
  bleeding: ['Hémorragie', 'نزيف', 'نزيف'],
  cardiac_arrest: ['Suspicion d’arrêt cardiaque', 'اشتباه بتوقف القلب', 'شك فتوقف القلب'],
  choking: ['Étouffement', 'اختناق', 'شرقة'],
  questionMissing: ['Question d’origine indisponible', 'السؤال الأصلي غير متاح', 'السؤال الأصلي ما متوفرش'],
  witness: ['Réponse du témoin', 'إجابة الشاهد', 'جواب الشاهد'],
  noActions: ['Aucun geste déclaré', 'لم يُصرّح بأي إجراء', 'ما تصرّح بحتى إجراء'],
  report: ['Bilan SecoursIA', 'تقرير SecoursIA', 'تقرير SecoursIA'],
  place: ['Lieu', 'الموقع', 'البلاصة'],
  incident: ['Incident', 'الحادث', 'الحادث'],
  lastIncident: ['Dernier incident identifié', 'آخر حادث تم تحديده', 'آخر حادث تحدّد'],
  call: ['Appel', 'المكالمة', 'المكالمة'],
  care: ['Prise en charge', 'التكفل', 'التكفل'],
  observations: ['Réponses confirmées', 'الإجابات المؤكدة', 'الأجوبة المؤكدة'],
  noAnswers: ['Aucune réponse confirmée', 'لا توجد إجابات مؤكدة', 'ما كاين حتى جواب مؤكّد'],
  actions: ['Gestes déclarés', 'الإجراءات المصرح بها', 'الإجراءات اللي تصرّح بها'],
  loadingReport: ['Chargement du bilan…', 'جارٍ تحميل التقرير…', 'كنحمّلو التقرير…'],
  reportError: ['Bilan indisponible. Vous pouvez réessayer.', 'التقرير غير متاح. يمكنك المحاولة مجدداً.', 'التقرير ما متوفرش. تقدر تعاود تجرّب.'],
  copy: ['Copier le bilan', 'نسخ التقرير', 'نسخ التقرير'],
  refresh: ['Actualiser le bilan', 'تحديث التقرير', 'حدّث التقرير'],
  copied: ['Bilan copié.', 'تم نسخ التقرير.', 'تنسخ التقرير.'],
  manual: ['Copie automatique indisponible. Sélectionnez le texte et copiez-le manuellement.', 'تعذّر النسخ التلقائي. حدد النص وانسخه يدوياً.', 'النسخ التلقائي ما خدمش. اختار النص ونسخو بيدك.'],
  copyText: ['Texte du bilan à copier', 'نص التقرير للنسخ', 'نص التقرير باش تنسخو'],

  mic: ['Dicter', 'إملاء', 'جاوب بالصوت'],
  voiceOn: ['Mode vocal automatique', 'الوضع الصوتي التلقائي', 'الصوت الأوتوماتيكي'],
  voiceHint: ['Avec ce mode, le micro s’ouvre au début et après chaque question lue.', 'عند تفعيل هذا الوضع، يعمل الميكروفون في البداية وبعد قراءة كل سؤال.', 'إلا شعلتي هاد الوضع، الميكرو كيخدم فالأول ومن بعد ما يتقرا كل سؤال.'],
  playbackOnly: ['Lecture automatique', 'القراءة التلقائية', 'القراية الأوتوماتيكية'],
  playbackHint: ['Dictée indisponible. Les fiches seront lues à partir du premier envoi.', 'الإملاء غير متاح. ستُقرأ البطاقات بعد إرسال الرسالة الأولى.', 'التسجيل ما متوفرش. البطاقات غادي يتقراو من بعد ما تصيفط أول رسالة.'],
  manualMic: ['Après un refus, utilisez le bouton de dictée pour réessayer.', 'بعد رفض الإذن، استخدم زر الإملاء للمحاولة مجدداً.', 'إلا رفضتي الإذن، استعمل زر التسجيل باش تعاود تجرّب.'],
  playing: ['Lecture de la fiche…', 'جارٍ تشغيل صوت البطاقة…', 'كنقراو البطاقة…'],
  stopPlaying: ['Arrêter la lecture', 'إيقاف القراءة', 'حبس القراية'],
  replay: ['Répéter la fiche', 'إعادة قراءة البطاقة', 'عاود قرا البطاقة'],
  audioError: ['Lecture indisponible. La fiche reste affichée.', 'الصوت غير متاح. تبقى البطاقة معروضة.', 'الصوت ما خدامش. البطاقة باقية باينة.'],
  waitingAudio: ['Aucun enregistrement pour la langue de cette session.', 'لا توجد تسجيلات بلغة هذه الجلسة.', 'ما كايناش تسجيلات بلغة هاد الجلسة.'],
  stop: ['Arrêter et transcrire', 'إيقاف وتحويل إلى نص', 'حبس وحوّل الكلام لنص'],
  cancelMic: ['Annuler la dictée', 'إلغاء الإملاء', 'لغي التسجيل'],
  requesting: ['Autorisez le microphone pour dicter.', 'اسمح باستخدام الميكروفون للإملاء.', 'سمح للميكروفون باش تجاوب بالصوت.'],
  recording: ['Enregistrement en cours…', 'جارٍ التسجيل…', 'كنسجلو الصوت…'],
  transcribing: ['Transcription en cours…', 'جارٍ تحويل الصوت إلى نص…', 'كنحوّلو الصوت لنص…'],
  review: ['Vérifiez et corrigez le texte avant de l’envoyer.', 'راجع النص وصححه قبل إرساله.', 'راجع النص وصححو قبل ما تصيفطو.'],
  micPrivacy: ['Le son est envoyé au serveur pour transcription. Dictez uniquement des données fictives.', 'يُرسل الصوت إلى الخادم لتحويله إلى نص. استخدم بيانات وهمية فقط.', 'الصوت كيتصيفط للسيرفر باش يتحوّل لنص. استعمل غير معلومات خيالية.'],
  pendingService: ['Transcription indisponible. Vous pouvez écrire votre réponse.', 'تحويل الصوت إلى نص غير متاح. يمكنك كتابة إجابتك.', 'تحويل الصوت لنص ما متوفرش. تقدر تكتب جوابك.'],
  denied: ['Accès au microphone refusé. Écrivez votre réponse.', 'رُفض إذن الميكروفون. اكتب إجابتك.', 'ما تسمحش للميكروفون. كتب جوابك.'],
  micError: ['Microphone indisponible. Écrivez votre réponse.', 'الميكروفون غير متاح. اكتب إجابتك.', 'الميكروفون ما خدامش. كتب جوابك.'],
  noSpeech: ['Aucune parole reconnue. Réessayez ou écrivez votre réponse.', 'لم يتم التعرف على كلام. أعد المحاولة أو اكتب إجابتك.', 'ما تفهم حتى كلام. عاود جرّب ولا كتب جوابك.'],
  invalidAudio: ['Enregistrement illisible. Réessayez ou écrivez votre réponse.', 'تعذّرت قراءة التسجيل. أعد المحاولة أو اكتب إجابتك.', 'ما قدرناش نقراو التسجيل. عاود جرّب ولا كتب جوابك.'],
  tooLong: ['Réponse trop longue. Dictez une réponse plus courte ou écrivez-la.', 'الإجابة طويلة جداً. أمْلِ إجابة أقصر أو اكتبها.', 'الجواب طويل بزاف. قصّرو ولا كتبو.'],
};

// Correspondances exactes pour les messages fixes du serveur et les erreurs.
// Tout message inconnu reste intact, sans traduction à la volée.
const messages = [
  ['Session expirée. Réessayez pour démarrer une nouvelle simulation.', 'انتهت الجلسة. أعد المحاولة لبدء محاكاة جديدة.', 'الجلسة سالات. عاود جرّب باش تبدا تجربة جديدة.'],
  ['Guidage suspendu. Issue de l’appel inconnue. Réessayez pour synchroniser la session.', 'التوجيه متوقف. نتيجة الاتصال غير معروفة. أعد المحاولة لمزامنة الجلسة.', 'التوجيه واقف. ما عارفينش نتيجة المكالمة. عاود جرّب باش تتحدّث الجلسة.'],
  ['Guidage suspendu. Réessayez pour enregistrer le relais ou la clôture.', 'التوجيه متوقف. حاول مجدداً لتسجيل التكفل أو الإنهاء.', 'التوجيه واقف. عاود جرّب باش يتسجّل التكفل ولا نهاية الجلسة.'],
  ['Connexion indisponible. Réessayez dans un instant.', 'الاتصال غير متاح. حاول بعد قليل.', 'الاتصال ما خدامش. عاود جرّب من بعد شوية.'],
  ['Décrivez une urgence fictive. Pour une urgence réelle, contactez les secours.', 'صِف حالة طارئة افتراضية. في حالة طوارئ حقيقية اتصل بالإسعاف.', 'وصف شي حالة مستعجلة خيالية. إلا كانت بصّح عيط للإسعاف.'],
  ['Guidage suspendu. Issue de l’appel inconnue. Suivez en priorité les consignes des secours.', 'التوجيه متوقف. نتيجة الاتصال غير معروفة. أعط الأولوية لتعليمات المسعفين.', 'التوجيه واقف. ما عارفينش نتيجة المكالمة. تبع تعليمات الإسعاف هي اللولة.'],
  ['Évaluation interrompue. Contactez les secours. Décrivez la situation actuelle.', 'توقف التقييم. اتصل بالإسعاف. صف الوضع الحالي.', 'التقييم وقف. عيط للإسعاف. وصف الحالة دابا.'],
  ['Évaluation interrompue.', 'توقف التقييم.', 'التقييم وقف.'],
  ['Un opérateur vous guide. Suivez uniquement ses consignes.', 'يوجّهك موظف الطوارئ. اتبع تعليماته فقط.', 'موظف الطوارئ كيوجّهك. تبع غير تعليماتو.'],
  ['Les secours ont pris le relais. Suivez leurs consignes.', 'تولى المسعفون المهمة. اتبع تعليماتهم.', 'الإسعاف تكلف بالحالة. تبع التعليمات ديالهم.'],
  ['Parcours terminé.', 'انتهى المسار.', 'المسار سالا.'],
  ['Reprise de l’évaluation. Décrivez la situation actuelle.', 'استئناف التقييم. صف الوضع الحالي.', 'غادي نعاودو التقييم. وصف الحالة دابا.'],
  ['Assistant réservé aux urgences simulées. Décrivez un incident fictif.', 'المساعد لمحاكاة حالات الطوارئ فقط. صف حادثاً افتراضياً.', 'المساعد غير للتدريب على الطوارئ. وصف حادث خيالي.'],
  ['Réponse non retenue. Répondez avec les boutons.', 'لم تُعتمد الإجابة. أجب باستخدام الأزرار.', 'الجواب ما تعتَمدش. جاوب بالأزرار.'],
  ['Réponse incertaine. Vérifiez la question avant de répondre.', 'الإجابة غير مؤكدة. راجع السؤال قبل الإجابة.', 'الجواب ما واضحش. راجع السؤال قبل ما تجاوب.'],
  ['Position GPS indisponible.', 'موقع GPS غير متاح.', 'GPS ما خدامش.'],
  ['Le GPS nécessite une connexion sécurisée.', 'يتطلب GPS اتصالاً آمناً.', 'خاص اتصال آمن باش يخدم GPS.'],
  ['Accès à la position refusé.', 'رُفض إذن الموقع.', 'ما تسمحش بتحديد البلاصة.'],
  ['Délai de localisation dépassé.', 'انتهت مهلة تحديد الموقع.', 'فات الوقت ديال تحديد البلاصة.'],
  ['Vous pouvez saisir une adresse ou un repère.', 'يمكنك إدخال عنوان أو مَعلم قريب.', 'تقدر تدخل العنوان ولا علامة قريبة.'],
  ['Ce brouillon ne correspond pas au lieu enregistré. Vérifiez-le avant de réessayer.', 'المسودة لا تطابق الموقع المسجل. راجعها قبل المحاولة.', 'المعلومات ما كتوافقش البلاصة المسجلة. راجعها قبل ما تعاود تجرّب.'],
  ['Enregistrement non confirmé. Vérifiez votre brouillon et réessayez.', 'لم يتأكد الحفظ. راجع المسودة وأعد المحاولة.', 'ما تأكّدش الحفظ. راجع المعلومات وعاود جرّب.'],
  ['Synthèse de simulation — ne constitue pas un constat médical.', 'ملخص محاكاة لا يشكل تقريراً طبياً.', 'ملخص ديال تجربة وماشي تقرير طبي.'],
  ['Une consigne affichée ne prouve pas qu’un geste a été effectué.', 'عرض تعليمات لا يثبت تنفيذ إجراء.', 'ظهور التعليمات ما كيعنيش أن الإجراء تدار.'],
  ['Inconnu', 'غير معروف', 'ما معروفش'],
  ['Hémorragie externe sévère', 'نزيف خارجي حاد', 'نزيف خارجي قوي'],
  ['Appel aux secours en cours ou résultat inconnu', 'الاتصال بالإسعاف جارٍ أو نتيجته غير معروفة', 'المكالمة مع الإسعاف جارية ولا النتيجة ما معروفةش'],
  ['Guidage par un opérateur des secours', 'توجيه من موظف الطوارئ', 'موظف الطوارئ كيوجّه الشاهد'],
  ['Prise en charge sur place par les secours', 'تكفّل المسعفون بالحالة في الموقع', 'الإسعاف تكلف بالحالة فالبلاصة'],
  ['Parcours clôturé', 'انتهى المسار', 'المسار سالا'],
  ['Orientation vers les secours, prise en charge non confirmée', 'توجيه إلى الإسعاف، التكفل غير مؤكد', 'توجّه للإسعاف، التكفل ما تأكّدش'],
  ['Aucun guidage professionnel confirmé', 'لم يتأكد وجود توجيه من مختص', 'ما تأكّدش توجيه من مختص'],
];

const safe = ['Contactez les secours et suivez leurs consignes. Aucun geste spécifique n’est proposé.',
  'اتصل بالإسعاف واتبع تعليماتهم. لا يُقترح أي إجراء محدد.',
  'عيط للإسعاف وتبع التعليمات ديالهم. ما كاين حتى إجراء محدّد مقترح.'];
messages.push(safe);
for (const prefix of [
  ['Classification indisponible.', 'التصنيف غير متاح.', 'التصنيف ما متوفرش.'],
  ['Référentiel indisponible ou incohérent.', 'المرجع غير متاح أو غير متسق.', 'المرجع ما متوفرش ولا فيه تناقض.'],
  ['Situation incertaine. Décrivez brièvement ce qui se passe.', 'الوضع غير واضح. صف ما يحدث باختصار.', 'الحالة ما واضحةش. وصف باختصار شنو واقع.'],
]) messages.push(prefix.map((text, i) => text + ' ' + safe[i]));

const catalog = new Map(Object.keys(languages).map((language, i) => {
  const t = Object.fromEntries(Object.entries(labels).map(([key, row]) => [key, row[i]]));
  const known = new Map([...Object.values(labels), ...messages].map(row => [row[0], row[i]]));
  return [language, {...t, languageCode: language, translate: value => known.get(value) ?? value}];
}));

export function ui(language = 'fr') {
  return catalog.get(language) || catalog.get('fr');
}
