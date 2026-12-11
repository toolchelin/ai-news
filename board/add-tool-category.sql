-- 이미 만든 게시판에 '직접 사용해본 툴' 분류를 더한다. SQL Editor에 붙여넣고 Run. (한 번만)
alter table public.posts
  drop constraint posts_category_check,
  add constraint posts_category_check check (category in ('후기', '문제점', '생각', '직접 사용해본 툴'));
