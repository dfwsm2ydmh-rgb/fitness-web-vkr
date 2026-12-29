-- 1. Сопоставление этапов отбора. В модели участвует только основная группа.
SELECT cohort, count(*) AS sites, count(DISTINCT host) AS hosts
FROM registry GROUP BY cohort;

-- 2. Приглашение и его контекст, одна строка на веб-ресурс.
SELECT cohort,first_intent,count(*) AS n,sum(any_class) AS class_anywhere,
       sum(any_card) AS card_anywhere
FROM sites_414 GROUP BY cohort,first_intent ORDER BY cohort,n DESC;

-- 3. Сравнение полноты наблюдений по группам.
SELECT segment,count(*) AS n,sum(signup) AS invitations,sum(all4) AS all_four,
       sum(fin_available) AS financial,sum(mobile_available) AS mobile,
       sum(fin_available*mobile_available) AS both_profiles
FROM target GROUP BY segment;

-- 4. Проверка происхождения факта. Например, первое совпадение и другие призывы на F067.
SELECT t.site_id,t.url,m.seq,m.char_end,m.intent,m.intent_end
FROM target t JOIN matches m USING(site_id)
WHERE m.feature='signup' AND m.char_end<=3000 AND t.site_id='F067' ORDER BY m.seq;

-- 5. Отчётность на уровне ИНН и года, расхождения показаны до дедупликации.
SELECT a.inn,a.year,a.net_income,a.net_income_alt,a.source,a.source_alt
FROM audit a WHERE a.same=0 ORDER BY abs(a.net_income-a.net_income_alt) DESC;

-- 6. Профили кластеров и доля страниц с пробным предложением.
SELECT cluster,medoid,sites,studios,round(100.0*trial/sites,1) AS trial_pct
FROM profiles ORDER BY cluster;

-- 7. Два способа выбора набора модулей. Взвешивание по числу сайтов в проверочной части.
SELECT segment,sum(n) AS n,round(sum(n*value_pool)/sum(n),4) AS pooled,
       round(sum(n*value_segment)/sum(n),4) AS separate,
       round(sum(n*delta)/sum(n),4) AS diff,sum(delta>0) AS better_folds
FROM held_out GROUP BY segment;

-- 8. Сценарный расчёт, а не частота поведения людей.
SELECT choice,wins,round(100*share,1) AS share_pct FROM scenario_summary
WHERE segment='studio' AND h=3000 AND gamma=1 ORDER BY wins DESC LIMIT 5;

-- 9. Проверка числа строк и заполненности ключей модели.
SELECT count(*),count(DISTINCT site_id),sum(revenue IS NOT NULL) FROM model_input;

-- 10. Поиск записей с разным составом маркеров при повторном извлечении.
SELECT site_id,url,changed_at_3000 FROM recheck WHERE n_changed>0;
