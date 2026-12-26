const ar = {
  app: 'منصة الذكاء المالي والتدقيق',
  demo: 'بيئة تجريبية: كل البيانات والأرقام هنا افتراضية',
  loading: 'جارٍ التحميل…',
  retry: 'إعادة المحاولة',
  save: 'حفظ', cancel: 'إلغاء', close: 'إغلاق', add: 'إضافة', yes: 'نعم', no: 'لا', all: 'الكل', none: 'بدون',
  reason: 'السبب', reason_hint: 'يُحفظ في سجل التدقيق', actions: 'إجراءات', search: 'بحث', status: 'الحالة', total: 'الإجمالي',
  previous: 'السابق', next: 'التالي', of_total: '{from}–{to} من {total}', required: 'مطلوب',
  switch_language: 'English', numerals: 'أرقام 123 / ١٢٣', sign_out: 'تسجيل الخروج', change_password: 'تغيير كلمة المرور', menu: 'القائمة',

  sign_in: 'تسجيل الدخول', email: 'البريد الإلكتروني', password: 'كلمة المرور',
  current_password: 'كلمة المرور الحالية', new_password: 'كلمة المرور الجديدة', password_rule: '12 حرفًا على الأقل',
  first_password: 'اختر كلمة مرور خاصة بك قبل المتابعة.',

  nav_overview: 'نظرة عامة', nav_imports: 'الاستيراد', nav_accounts: 'دليل الحسابات', nav_tb: 'موازين المراجعة',
  nav_periods: 'السنوات والفترات', nav_audit: 'سجل التدقيق', nav_admin: 'الإدارة',
  company: 'الشركة', no_company: 'لا توجد شركة مرتبطة بحسابك بعد',
  no_company_admin: 'أضف شركة من صفحة الإدارة، ثم امنح نفسك أو غيرك دورًا فيها.',
  no_company_user: 'اطلب من مدير النظام منحك صلاحية على شركة.',

  role_accountant: 'محاسب', role_financial_manager: 'مدير مالي', role_internal_auditor: 'مدقق داخلي', role_executive: 'إدارة تنفيذية',
  type_asset: 'أصول', type_liability: 'التزامات', type_equity: 'حقوق ملكية', type_income: 'إيرادات', type_expense: 'مصروفات',
  type_null: 'غير مصنف',
  kind_trial_balance: 'ميزان مراجعة', kind_chart_of_accounts: 'دليل حسابات',
  st_uploaded: 'بانتظار مطابقة الأعمدة', st_draft: 'مسودة', st_submitted: 'بانتظار الاعتماد', st_posted: 'مُرحّل',
  st_superseded: 'استُبدل بنسخة أحدث', st_cancelled: 'ملغى',

  latest_tb: 'آخر ميزان مراجعة معتمد', as_at: 'كما في {date}', no_tb: 'لم يُعتمد أي ميزان مراجعة بعد',
  no_tb_hint: 'أضف سنة مالية، ثم ارفع ملف الميزان من صفحة الاستيراد.', open: 'فتح',
  waiting_approval: 'بانتظار الاعتماد', drafts: 'مسودات استيراد', accounts_count: 'الحسابات', unclassified: 'حسابات غير مصنفة',
  coverage: 'الفترات التي لها ميزان معتمد', covered: 'له ميزان معتمد', not_covered: 'لا يوجد ميزان', closed: 'مقفلة', opened: 'مفتوحة',

  new_import: 'استيراد ملف', choose_file: 'اختر ملفًا', file_hint: 'Excel ‏(xlsx، xlsm) أو CSV', upload: 'رفع الملف', file: 'الملف',
  uploading: 'جارٍ الرفع…', import_kind: 'نوع البيانات', imported_by: 'بواسطة', date: 'التاريخ', period: 'الفترة',
  errors: 'أخطاء', warnings: 'تنبيهات', no_imports: 'لا توجد عمليات استيراد بعد', no_imports_hint: 'ارفع دليل الحسابات أولًا، ثم ميزان المراجعة.',
  uploaded_before: 'سبق رفع هذا الملف نفسه لهذه الشركة.', download_original: 'تنزيل الملف الأصلي',

  step_map: 'مطابقة الأعمدة', step_review: 'المراجعة والتصحيح', step_approve: 'الاعتماد',
  sheet: 'الورقة', header_row: 'صف العناوين', header_rows: 'عدد صفوف العناوين', one_row: 'صف واحد', two_rows: 'صفان',
  map_intro: 'حدد ما يحتويه كل عمود. الاقتراحات مبنية على العناوين فقط، فراجعها قبل المتابعة.',
  ambiguous: 'العنوان «مدين / دائن» لا يوضح إن كان رصيدًا أم حركة. تأكد من الاختيار.', ignore_column: 'تجاهل العمود', confirm_this: 'تأكد من هذا العمود',
  signed_hint: 'في عمود الرصيد الواحد: الموجب مدين والسالب دائن.',
  f_code: 'رقم الحساب', f_name: 'اسم الحساب', f_name_ar: 'الاسم بالعربية', f_name_en: 'الاسم بالإنجليزية', f_type: 'نوع الحساب', f_parent_code: 'الحساب الأب',
  f_opening_debit: 'افتتاحي مدين', f_opening_credit: 'افتتاحي دائن', f_opening_balance: 'رصيد افتتاحي', f_movement_debit: 'حركة مدين', f_movement_credit: 'حركة دائن',
  f_closing_debit: 'ختامي مدين', f_closing_credit: 'ختامي دائن', f_closing_balance: 'رصيد ختامي',
  g_opening: 'الرصيد الافتتاحي', g_movement: 'الحركة', g_closing: 'الرصيد الختامي', debit: 'مدين', credit: 'دائن', difference: 'الفرق',
  period_end: 'الميزان كما في نهاية', movement_scope: 'الحركة في الملف تغطي', scope_month: 'الشهر فقط', scope_ytd: 'من بداية السنة المالية', choose: 'اختر…',
  no_periods: 'لا توجد فترات مفتوحة. يضيف المدير المالي السنة المالية من صفحة السنوات والفترات.',
  create_missing: 'أنشئ الحسابات غير الموجودة في الدليل', create_missing_hint: 'تُضاف «غير مصنفة» إلى أن يصنفها مستخدم. لن يخمّن النظام نوعها.',
  apply_mapping: 'تطبيق وفحص البيانات', remap: 'تعديل المطابقة', remap_warning: 'إعادة التطبيق تبدأ من الملف الأصلي وتلغي التصحيحات والاستبعادات في هذه المسودة. تبقى محفوظة في سجل التدقيق.',
  balanced: 'متوازن', not_balanced: 'غير متوازن', in_limit: 'فرق ضمن المسموح', closing_derived: 'الملف لا يحتوي على رصيد ختامي، فحُسب من الافتتاحي والحركة.',
  repeated_title: 'صفوف مكررة تحتاج إلى استبعاد', repeated_body: 'إجماليات أو عناوين أو حسابات رئيسية تكرر أرصدة الحسابات الفرعية. تبقى في الملف الأصلي ولا تدخل في الأرصدة.',
  exclude_repeated: 'استبعاد {count} صفًا', exclude: 'استبعاد', include: 'إعادة', excluded: 'مستبعد', corrected: 'مُصحح', correct_value: 'تصحيح قيمة',
  row: 'الصف', source_value: 'القيمة في الملف', new_value: 'القيمة الصحيحة', field: 'الحقل', issues: 'الملاحظات', no_rows_filter: 'لا توجد صفوف في هذا العرض',
  submit: 'إرسال للاعتماد', submit_blocked: 'عالج الأخطاء ({count}) قبل الإرسال.', approve: 'اعتماد وترحيل', send_back: 'إعادة للتعديل', cancel_import: 'إلغاء الاستيراد',
  approve_intro: 'بعد الاعتماد لا يمكن تعديل هذه الأرقام. أي تغيير لاحق يكون بنسخة جديدة.',
  replace_tb: 'لهذه الفترة ميزان معتمد. أوافق على استبداله، مع الاحتفاظ بالنسخة السابقة كاملة.',
  replace_accounts: 'أوافق على تحديث {count} من الحسابات الموجودة بقيم هذا الملف.',
  own_import: 'أنت من أعدّ هذا الاستيراد، وإعدادات الشركة تشترط أن يعتمده شخص آخر.', only_manager: 'بانتظار اعتماد المدير المالي.',
  prepared_by: 'أعدّه', submitted_by: 'أرسله', decided_by: 'اتخذ القرار', note: 'ملاحظة', rows_count: '{count} صفًا', fingerprint: 'بصمة الملف',

  add_account: 'إضافة حساب', edit_account: 'تعديل الحساب', active: 'نشط', inactive: 'موقوف', classify_as: 'صنّف المحدد ({count}) كـ', apply: 'تطبيق',
  no_accounts: 'دليل الحسابات فارغ', no_accounts_hint: 'استورده من ملف Excel أو أضف الحسابات يدويًا.', no_match: 'لا توجد نتائج مطابقة', select: 'تحديد',

  version_active: 'النسخة المعتمدة', version_old: 'نسخة سابقة', posted_at: 'رُحّل في', trace: 'المصدر', trace_title: 'مصدر أرصدة الحساب {code}',
  trace_cell: 'الخلايا الأصلية في الصف {row}', not_in_file: 'غير موجود في الملف', trace_corrected: 'صُحّحت من «{from}» إلى «{to}»', accounts_n: '{count} حسابًا',

  add_year: 'إضافة سنة مالية', year_name: 'اسم السنة', year_start: 'تاريخ البداية', year_hint: 'تُنشأ 12 فترة شهرية تلقائيًا.', no_years: 'لا توجد سنوات مالية بعد',
  close_period: 'إقفال', reopen_period: 'إعادة فتح',
  before: 'قبل', after: 'بعد', user: 'المستخدم', action: 'العملية', older: 'عرض الأقدم', no_log: 'لا توجد عمليات مسجلة', details: 'التفاصيل', system: 'النظام',

  companies: 'الشركات', users: 'المستخدمون', add_company: 'إضافة شركة', edit_company: 'إعدادات الشركة', code: 'الرمز', name_ar: 'الاسم بالعربية', name_en: 'الاسم بالإنجليزية', currency: 'العملة',
  tolerance: 'فرق التوازن المسموح', separate_approver: 'يشترط أن يعتمد الاستيراد شخص غير من أعدّه', separate_short: 'اعتماد منفصل',
  add_user: 'إضافة مستخدم', full_name: 'الاسم الكامل', temp_password: 'كلمة مرور مؤقتة', temp_hint: 'سيُطلب من المستخدم تغييرها عند أول دخول.', system_admin: 'مدير النظام', system_admin_hint: 'يدير الشركات والمستخدمين، ولا يرى الدفاتر إلا بدور في الشركة.',
  roles_in: 'الأدوار في الشركات', no_access: 'بلا صلاحية', disable: 'إيقاف', enable: 'تفعيل', reset_password: 'كلمة مرور جديدة', you: 'أنت',

  i_invalid_number: '«{value}» ليس رقمًا واضحًا', i_rounded: 'قُرّبت القيمة إلى أربع منازل عشرية', i_negative_amount: 'مبلغ سالب في عمود {field}: {value}',
  i_total_row: 'صف إجمالي، يجب استبعاده', i_label_row: 'صف عنوان بلا حساب، يجب استبعاده', i_summary_account: 'حساب رئيسي يكرر حساباته الفرعية، يجب استبعاده',
  i_missing_code: 'رقم الحساب مفقود', i_missing_name: 'اسم الحساب مفقود', i_code_too_long: 'رقم الحساب أطول من المسموح', i_name_too_long: 'اسم الحساب أطول من المسموح',
  i_roll_forward: 'الافتتاحي مع الحركة = {expected}، بينما الختامي في الملف {actual}', i_both_sides: 'رصيد مدين ودائن في الوقت نفسه',
  i_unexpected_side: 'رصيد {balance} على عكس الطبيعة المعتادة لنوع الحساب ({type})', i_inactive_account: 'الحساب موقوف في الدليل', i_unknown_account: 'الحساب غير موجود في الدليل',
  i_new_account: 'حساب جديد سيُضاف غير مصنف', i_duplicate_code: 'رقم الحساب مكرر {count} مرات', i_opening_mismatch: 'الافتتاحي {opening} لا يطابق ختامي الفترة السابقة {previous}',
  i_no_rows: 'لا توجد حسابات في الملف', i_unbalanced: '{field}: المدين لا يساوي الدائن، والفرق {difference}', i_within_tolerance: '{field}: فرق {difference} ضمن الحد المسموح',
  i_control_total: '{field}: إجمالي الملف في الصف {row} (مدين {file_debit}، دائن {file_credit}) لا يطابق المجموع المحسوب (مدين {debit}، دائن {credit})',
  i_account_disappeared: 'الحساب {account} له رصيد سابق {previous} وغير موجود في هذا الملف',
  i_type_unrecognised: 'نوع الحساب «{value}» غير معروف، وسيبقى غير مصنف', i_type_missing: 'نوع الحساب غير محدد', i_account_changes: 'يختلف عن الدليل الحالي في: {fields}',
  i_parent_not_found: 'الحساب الأب «{value}» غير موجود', i_parent_cycle: 'الحساب الأب يعود إلى الحساب نفسه',

  a_company_create: 'إضافة شركة', a_company_update: 'تعديل إعدادات الشركة', a_membership_set: 'تغيير دور مستخدم', a_fiscal_year_create: 'إضافة سنة مالية', a_period_close: 'إقفال فترة', a_period_reopen: 'إعادة فتح فترة', a_account_create: 'إضافة حساب', a_account_update: 'تعديل حساب', a_account_classify: 'تصنيف حسابات', a_account_create_from_import: 'إضافة حسابات من ملف', a_trial_balance_supersede: 'استبدال ميزان معتمد', a_import_upload: 'رفع ملف', a_import_map: 'مطابقة الأعمدة', a_import_correct: 'تصحيح قيمة', a_import_exclude: 'استبعاد صفوف', a_import_include: 'إعادة صفوف مستبعدة', a_import_submit: 'إرسال للاعتماد', a_import_approve: 'اعتماد وترحيل', a_import_send_back: 'إعادة للتعديل', a_import_cancel: 'إلغاء استيراد', a_import_download: 'تنزيل الملف الأصلي',

  e_unknown: 'تعذر إتمام العملية. حاول مرة أخرى.', e_network: 'تعذر الاتصال بالخادم. تحقق من الشبكة ثم أعد المحاولة.', e_not_signed_in: 'انتهت الجلسة. سجّل الدخول من جديد.',
  e_login_failed: 'البريد أو كلمة المرور غير صحيحة. بعد عدة محاولات خاطئة يتوقف الحساب {minutes} دقيقة.', e_forbidden: 'دورك لا يسمح بهذه العملية.', e_not_found: 'العنصر غير موجود.', e_bad_request: 'طلب غير صالح.',
  e_invalid_input: 'تحقق من الحقول: {fields}', e_must_change_password: 'غيّر كلمة المرور أولًا.', e_current_password_wrong: 'كلمة المرور الحالية غير صحيحة.', e_password_unchanged: 'اختر كلمة مرور مختلفة عن الحالية.', e_password_too_short: 'كلمة المرور تحتاج إلى {min} حرفًا على الأقل.',
  e_code_taken: 'هذا الرمز مستخدم.', e_email_taken: 'هذا البريد مسجل.', e_cannot_change_self: 'لا يمكنك تعديل حسابك من هنا.', e_name_required: 'أدخل الرقم واسمًا واحدًا على الأقل.',
  e_parent_not_found: 'الحساب الأب غير موجود في الدليل.', e_parent_cycle: 'لا يمكن أن يكون الحساب تابعًا لنفسه.', e_year_start_first_of_month: 'يجب أن تبدأ السنة المالية في أول الشهر.', e_year_overlaps: 'تتداخل هذه السنة مع سنة موجودة.',
  e_file_too_large: 'الملف أكبر من الحد المسموح.', e_file_unreadable: 'تعذرت قراءة الملف. تأكد أنه غير محمي بكلمة مرور وغير تالف.', e_too_many_rows: 'الملف يحتوي على أكثر من {max} صف.', e_old_excel_format: 'صيغة xls قديمة. احفظ الملف بصيغة xlsx ثم ارفعه.', e_file_type_unsupported: 'نوع الملف غير مدعوم. استخدم xlsx أو csv.', e_file_empty: 'الملف فارغ.',
  e_sheet_or_header_invalid: 'الورقة أو صف العناوين غير صحيح.', e_mapping_invalid: 'مطابقة الأعمدة غير صحيحة.', e_mapping_column_twice: 'اختير العمود نفسه أكثر من مرة.', e_mapping_code_required: 'حدد عمود رقم الحساب.', e_mapping_name_required: 'حدد عمود اسم الحساب.',
  e_mapping_pair_incomplete: 'حدد عمودي المدين والدائن معًا.', e_mapping_pair_and_balance: 'اختر إما عمودي مدين ودائن أو عمود رصيد واحد، لا كليهما.', e_mapping_closing_required: 'حدد الرصيد الختامي، أو الافتتاحي مع الحركة.',
  e_period_required: 'اختر الفترة.', e_period_closed: 'الفترة مقفلة.', e_movement_scope_required: 'حدد ما تغطيه الحركة في الملف.', e_wrong_status: 'تغيرت حالة هذا الاستيراد. حدّث الصفحة.', e_has_errors: 'توجد أخطاء ({count}) تمنع المتابعة.',
  e_separate_approver_required: 'يجب أن يعتمده شخص غير من أعدّه.', e_reason_required: 'اكتب سبب الاستبدال.', e_replace_required: 'يلزم التصريح بالاستبدال قبل الاعتماد.',
}

export type Key = keyof typeof ar

const en: Record<Key, string> = {
  app: 'Financial Intelligence & Audit Platform',
  demo: 'Demo environment: every record and figure here is fictional',
  loading: 'Loading…', retry: 'Try again',
  save: 'Save', cancel: 'Cancel', close: 'Close', add: 'Add', yes: 'Yes', no: 'No', all: 'All', none: 'None',
  reason: 'Reason', reason_hint: 'Kept in the audit log', actions: 'Actions', search: 'Search', status: 'Status', total: 'Total',
  previous: 'Previous', next: 'Next', of_total: '{from}–{to} of {total}', required: 'Required',
  switch_language: 'العربية', numerals: 'Digits 123 / ١٢٣', sign_out: 'Sign out', change_password: 'Change password', menu: 'Menu',

  sign_in: 'Sign in', email: 'Email', password: 'Password', current_password: 'Current password', new_password: 'New password', password_rule: 'At least 12 characters',
  first_password: 'Choose your own password before you continue.',

  nav_overview: 'Overview', nav_imports: 'Imports', nav_accounts: 'Chart of accounts', nav_tb: 'Trial balances', nav_periods: 'Years and periods', nav_audit: 'Audit log', nav_admin: 'Administration',
  company: 'Company', no_company: 'Your account has no company yet', no_company_admin: 'Add a company in Administration, then give yourself or others a role in it.', no_company_user: 'Ask the system administrator to give you access to a company.',

  role_accountant: 'Accountant', role_financial_manager: 'Financial manager', role_internal_auditor: 'Internal auditor', role_executive: 'Executive management',
  type_asset: 'Asset', type_liability: 'Liability', type_equity: 'Equity', type_income: 'Income', type_expense: 'Expense', type_null: 'Unclassified',
  kind_trial_balance: 'Trial balance', kind_chart_of_accounts: 'Chart of accounts',
  st_uploaded: 'Columns not mapped', st_draft: 'Draft', st_submitted: 'Waiting for approval', st_posted: 'Posted', st_superseded: 'Replaced by a newer version', st_cancelled: 'Cancelled',

  latest_tb: 'Latest approved trial balance', as_at: 'As at {date}', no_tb: 'No trial balance approved yet', no_tb_hint: 'Add a fiscal year, then upload the trial balance in Imports.', open: 'Open',
  waiting_approval: 'Waiting for approval', drafts: 'Import drafts', accounts_count: 'Accounts', unclassified: 'Unclassified accounts',
  coverage: 'Periods with an approved trial balance', covered: 'Approved trial balance', not_covered: 'No trial balance', closed: 'Closed', opened: 'Open',

  new_import: 'Import a file', choose_file: 'Choose a file', file_hint: 'Excel (xlsx, xlsm) or CSV', upload: 'Upload file', file: 'File', uploading: 'Uploading…', import_kind: 'Data type', imported_by: 'By', date: 'Date', period: 'Period',
  errors: 'Errors', warnings: 'Warnings', no_imports: 'No imports yet', no_imports_hint: 'Upload the chart of accounts first, then the trial balance.', uploaded_before: 'This exact file was uploaded before for this company.', download_original: 'Download original file',

  step_map: 'Map columns', step_review: 'Review and correct', step_approve: 'Approve',
  sheet: 'Sheet', header_row: 'Header row', header_rows: 'Header height', one_row: 'One row', two_rows: 'Two rows',
  map_intro: 'Say what each column holds. Suggestions come from the headers alone, so check them before you continue.',
  ambiguous: 'A bare “Debit / Credit” header does not say whether it is a balance or a movement. Check the choice.', ignore_column: 'Ignore column', confirm_this: 'Check this column', signed_hint: 'In a single balance column, positive is debit and negative is credit.',
  f_code: 'Account code', f_name: 'Account name', f_name_ar: 'Arabic name', f_name_en: 'English name', f_type: 'Account type', f_parent_code: 'Parent account',
  f_opening_debit: 'Opening debit', f_opening_credit: 'Opening credit', f_opening_balance: 'Opening balance', f_movement_debit: 'Movement debit', f_movement_credit: 'Movement credit', f_closing_debit: 'Closing debit', f_closing_credit: 'Closing credit', f_closing_balance: 'Closing balance',
  g_opening: 'Opening balance', g_movement: 'Movement', g_closing: 'Closing balance', debit: 'Debit', credit: 'Credit', difference: 'Difference',
  period_end: 'Trial balance as at the end of', movement_scope: 'Movements in the file cover', scope_month: 'The month only', scope_ytd: 'Fiscal year to date', choose: 'Choose…',
  no_periods: 'There are no open periods. A financial manager adds the fiscal year in Years and periods.', create_missing: 'Create accounts that are not in the chart', create_missing_hint: 'They stay “unclassified” until a user classifies them. The system never guesses the type.',
  apply_mapping: 'Apply and check data', remap: 'Change mapping', remap_warning: 'Applying again restarts from the original file and drops corrections and exclusions in this draft. They stay in the audit log.',
  balanced: 'Balanced', not_balanced: 'Not balanced', in_limit: 'Within allowed limit', closing_derived: 'The file has no closing balance, so it was calculated from opening and movement.',
  repeated_title: 'Repeated rows to exclude', repeated_body: 'Totals, headings or parent accounts that repeat the balances of detailed accounts. They stay in the original file and are left out of the balances.',
  exclude_repeated: 'Exclude {count} rows', exclude: 'Exclude', include: 'Restore', excluded: 'Excluded', corrected: 'Corrected', correct_value: 'Correct a value',
  row: 'Row', source_value: 'Value in the file', new_value: 'Correct value', field: 'Field', issues: 'Findings', no_rows_filter: 'No rows in this view',
  submit: 'Submit for approval', submit_blocked: 'Resolve the errors ({count}) before submitting.', approve: 'Approve and post', send_back: 'Send back', cancel_import: 'Cancel import',
  approve_intro: 'Once approved, these figures cannot be edited. Any later change is a new version.', replace_tb: 'This period already has an approved trial balance. I authorize replacing it; the earlier version is kept in full.', replace_accounts: 'I authorize updating {count} existing accounts with the values in this file.',
  own_import: 'You prepared this import, and the company requires someone else to approve it.', only_manager: 'Waiting for the financial manager to approve.',
  prepared_by: 'Prepared by', submitted_by: 'Submitted by', decided_by: 'Decided by', note: 'Note', rows_count: '{count} rows', fingerprint: 'File fingerprint',

  add_account: 'Add account', edit_account: 'Edit account', active: 'Active', inactive: 'Inactive', classify_as: 'Classify selected ({count}) as', apply: 'Apply', no_accounts: 'The chart of accounts is empty', no_accounts_hint: 'Import it from Excel or add accounts by hand.', no_match: 'Nothing matches', select: 'Select',

  version_active: 'Approved version', version_old: 'Earlier version', posted_at: 'Posted', trace: 'Source', trace_title: 'Source of account {code}', trace_cell: 'Original cells in row {row}', not_in_file: 'Not in the file', trace_corrected: 'Corrected from “{from}” to “{to}”', accounts_n: '{count} accounts',

  add_year: 'Add fiscal year', year_name: 'Year name', year_start: 'Start date', year_hint: 'Twelve monthly periods are created for you.', no_years: 'No fiscal years yet', close_period: 'Close', reopen_period: 'Reopen',
  before: 'Before', after: 'After', user: 'User', action: 'Action', older: 'Show older', no_log: 'Nothing recorded', details: 'Details', system: 'System',

  companies: 'Companies', users: 'Users', add_company: 'Add company', edit_company: 'Company settings', code: 'Code', name_ar: 'Arabic name', name_en: 'English name', currency: 'Currency', tolerance: 'Allowed balance difference', separate_approver: 'Someone other than the preparer must approve imports', separate_short: 'Separate approval',
  add_user: 'Add user', full_name: 'Full name', temp_password: 'Temporary password', temp_hint: 'The user must change it at first sign-in.', system_admin: 'System administrator', system_admin_hint: 'Manages companies and users. Sees the books only with a role in the company.',
  roles_in: 'Company roles', no_access: 'No access', disable: 'Disable', enable: 'Enable', reset_password: 'New password', you: 'You',

  i_invalid_number: '“{value}” is not a clear number', i_rounded: 'Rounded to four decimal places', i_negative_amount: 'Negative amount in {field}: {value}', i_total_row: 'Total row, must be excluded', i_label_row: 'Heading without an account, must be excluded', i_summary_account: 'Parent account that repeats its detailed accounts, must be excluded',
  i_missing_code: 'Account code is missing', i_missing_name: 'Account name is missing', i_code_too_long: 'Account code is too long', i_name_too_long: 'Account name is too long', i_roll_forward: 'Opening plus movement is {expected}, but the file closes at {actual}', i_both_sides: 'Has both a debit and a credit balance',
  i_unexpected_side: 'Balance {balance} is on the unusual side for this type ({type})', i_inactive_account: 'Account is inactive in the chart', i_unknown_account: 'Account is not in the chart', i_new_account: 'New account, will be added unclassified', i_duplicate_code: 'Account code appears {count} times', i_opening_mismatch: 'Opening {opening} differs from the previous closing {previous}',
  i_no_rows: 'The file has no accounts', i_unbalanced: '{field}: debit does not equal credit, difference {difference}', i_within_tolerance: '{field}: difference {difference} is within the allowed limit', i_control_total: '{field}: the file total in row {row} (debit {file_debit}, credit {file_credit}) differs from the calculated total (debit {debit}, credit {credit})', i_account_disappeared: 'Account {account} had a previous balance of {previous} and is not in this file',
  i_type_unrecognised: 'Account type “{value}” is not recognised and stays unclassified', i_type_missing: 'Account type is not set', i_account_changes: 'Differs from the current chart in: {fields}', i_parent_not_found: 'Parent account “{value}” does not exist', i_parent_cycle: 'The parent account leads back to this account',

  a_company_create: 'Company added', a_company_update: 'Company settings changed', a_membership_set: 'User role changed', a_fiscal_year_create: 'Fiscal year added', a_period_close: 'Period closed', a_period_reopen: 'Period reopened', a_account_create: 'Account added', a_account_update: 'Account changed', a_account_classify: 'Accounts classified', a_account_create_from_import: 'Accounts added from import', a_trial_balance_supersede: 'Approved trial balance replaced', a_import_upload: 'File uploaded', a_import_map: 'Columns mapped', a_import_correct: 'Value corrected', a_import_exclude: 'Rows excluded', a_import_include: 'Rows restored', a_import_submit: 'Submitted for approval', a_import_approve: 'Approved and posted', a_import_send_back: 'Sent back', a_import_cancel: 'Import cancelled', a_import_download: 'Original file downloaded',

  e_unknown: 'That did not work. Try again.', e_network: 'Cannot reach the server. Check the connection and try again.', e_not_signed_in: 'Your session has ended. Sign in again.', e_login_failed: 'The email or password is wrong. After several wrong attempts the account pauses for {minutes} minutes.', e_forbidden: 'Your role does not allow this.', e_not_found: 'That item does not exist.', e_bad_request: 'Invalid request.',
  e_invalid_input: 'Check these fields: {fields}', e_must_change_password: 'Change your password first.', e_current_password_wrong: 'The current password is wrong.', e_password_unchanged: 'Choose a password different from the current one.', e_password_too_short: 'The password needs at least {min} characters.', e_code_taken: 'That code is in use.', e_email_taken: 'That email is already registered.', e_cannot_change_self: 'You cannot change your own account here.', e_name_required: 'Enter a code and at least one name.',
  e_parent_not_found: 'The parent account is not in the chart.', e_parent_cycle: 'An account cannot belong to itself.', e_year_start_first_of_month: 'A fiscal year must start on the first of a month.', e_year_overlaps: 'This year overlaps an existing one.',
  e_file_too_large: 'The file is larger than allowed.', e_file_unreadable: 'The file cannot be read. Check that it has no password and is not damaged.', e_too_many_rows: 'The file has more than {max} rows.', e_old_excel_format: 'This is the old xls format. Save it as xlsx and upload again.', e_file_type_unsupported: 'Unsupported file type. Use xlsx or csv.', e_file_empty: 'The file is empty.',
  e_sheet_or_header_invalid: 'The sheet or header row is not valid.', e_mapping_invalid: 'The column mapping is not valid.', e_mapping_column_twice: 'The same column is chosen more than once.', e_mapping_code_required: 'Choose the account code column.', e_mapping_name_required: 'Choose the account name column.', e_mapping_pair_incomplete: 'Choose both the debit and the credit column.', e_mapping_pair_and_balance: 'Choose either debit and credit columns or one balance column, not both.', e_mapping_closing_required: 'Choose the closing balance, or the opening balance with movements.',
  e_period_required: 'Choose a period.', e_period_closed: 'The period is closed.', e_movement_scope_required: 'Say what the movements in the file cover.', e_wrong_status: 'This import has changed status. Refresh the page.', e_has_errors: 'There are errors ({count}) in the way.', e_separate_approver_required: 'Someone other than the preparer must approve it.', e_reason_required: 'Give a reason for the replacement.', e_replace_required: 'Authorize the replacement before approving.',
}

export const messages = { ar, en }
