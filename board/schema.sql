-- Supabase 대시보드 → SQL Editor 에 전체를 붙여넣고 Run. (한 번만)
-- 방문자(anon)는 읽기, 글쓰기, 신고만 할 수 있다. 수정·삭제는 운영자가 Table Editor에서 한다.

create table public.posts (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  parent_id bigint references public.posts(id) on delete cascade,  -- 있으면 댓글
  category text not null check (category in ('후기', '문제점', '생각', '직접 사용해본 툴')),
  nickname text not null check (char_length(btrim(nickname)) between 1 and 20),
  body text not null check (char_length(btrim(body)) between 2 and 2000),
  hidden boolean not null default false
);
create index on public.posts (parent_id, id desc);

-- 도배 방지와 신고 중복 방지용. 접속 주소는 알아볼 수 없게 바꿔서(해시) 저장하고 방문자는 읽을 수 없다.
create table public.write_log (who text not null, at timestamptz not null default now());
create index on public.write_log (who, at);
create table public.reports (
  post_id bigint not null references public.posts(id) on delete cascade,
  who text not null,
  at timestamptz not null default now(),
  primary key (post_id, who)
);
create table public.secret (salt text not null);
insert into public.secret values (gen_random_uuid()::text);

alter table public.posts enable row level security;
alter table public.write_log enable row level security;
alter table public.reports enable row level security;
alter table public.secret enable row level security;

revoke all on public.posts, public.write_log, public.reports, public.secret from anon, authenticated;
grant select (id, created_at, parent_id, category, nickname, body) on public.posts to anon;
grant insert (parent_id, category, nickname, body) on public.posts to anon;
grant select (hidden) on public.posts to anon;
-- 숨긴 글의 댓글도 함께 안 보이게 한다
create function public.parent_visible(target bigint) returns boolean language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.posts where id = target and not hidden)
$$;
create policy read_visible on public.posts for select to anon
  using (not hidden and (parent_id is null or public.parent_visible(parent_id)));
create policy write_new on public.posts for insert to anon with check (not hidden);

create function public.visitor() returns text language sql stable security definer set search_path = '' as $$
  -- 방문자가 꾸며낼 수 있는 x-forwarded-for는 쓰지 않는다
  select md5(salt || coalesce(current_setting('request.headers', true)::json ->> 'cf-connecting-ip', 'unknown')) from public.secret
$$;

create function public.check_post() returns trigger language plpgsql security definer set search_path = '' as $$
declare me text := public.visitor();
begin
  new.nickname := btrim(new.nickname);
  new.body := btrim(new.body);
  if new.nickname || ' ' || new.body ~* '(https?://|www\.)' then
    raise exception '링크는 올릴 수 없어요';
  end if;
  if new.parent_id is not null and not exists (
    select 1 from public.posts where id = new.parent_id and parent_id is null and not hidden) then
    raise exception '댓글을 달 글이 없어요';
  end if;
  perform pg_advisory_xact_lock(727001);  -- 동시에 보내도 개수 제한이 지켜지게
  delete from public.write_log where at < now() - interval '1 day';
  if (select count(*) from public.write_log where who = me and at > now() - interval '1 minute') >= 3
     or (select count(*) from public.write_log where who = me) >= 40
     or (select count(*) from public.write_log where at > now() - interval '1 hour') >= 200 then
    raise exception '글이 너무 자주 올라와요. 잠시 뒤에 다시 해 주세요';
  end if;
  insert into public.write_log (who) values (me);
  return new;
end $$;
create trigger check_post before insert on public.posts for each row execute function public.check_post();

-- 서로 다른 5곳에서 신고하면 자동으로 숨긴다. 되살리려면 hidden 체크를 풀고 reports의 해당 행을 지운다.
create function public.report_post(target bigint) returns void language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.reports where who = public.visitor() and at > now() - interval '1 day') >= 5 then
    raise exception '오늘은 더 신고할 수 없어요. 인스타그램 DM으로 알려 주세요';
  end if;
  if not exists (select 1 from public.posts where id = target) then return; end if;
  insert into public.reports values (target, public.visitor()) on conflict do nothing;
  if (select count(*) from public.reports where post_id = target) >= 5 then
    update public.posts set hidden = true where id = target;
  end if;
end $$;

revoke execute on function public.visitor(), public.check_post(), public.report_post(bigint) from public, anon, authenticated;
grant execute on function public.report_post(bigint), public.parent_visible(bigint) to anon;
