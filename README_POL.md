# Aviso de Política de Privacidade — Teste Técnico (Time Mercado Eletrônico)

Funcionalidade de notificação de alteração da política de privacidade: após o login, se o usuário ainda não aceitou a **versão vigente**, é exibido um **modal** com o texto dos termos e um botão de confirmação. O aceite é **persistido** para não notificar de novo, e o painel administrativo mostra, na **grid de usuários**, quem já aceitou.

- **Stack:** Python 3.10+ (somente biblioteca padrão, **sem dependências**), SQLite, HTML/JS puro.
- **Por que essa stack:** o enunciado permite qualquer tecnologia. Escolhi uma stack que roda com um único comando em qualquer máquina, deixando o foco nas regras de negócio e na arquitetura. Magento não foi usado (diferencial opcional).

## 1. Concepção e implementação

| Requisito | Onde está |
|---|---|
| Modal com texto dos termos e botão de confirmação | `static/index.html` (modal) + `GET /api/notice` |
| Botão para ativar/desativar a notificação | Checkbox "Exibir notificação" em `/admin` (`enabled`) |
| Texto da notificação com os termos | Campos título e texto em `/admin` |
| Verificar aceite prévio (evitar múltiplas notificações) | `PrivacyNoticeService.notice_for()` consulta a tabela `acceptances` |
| Grid de usuários com status do aceite | Tabela em `/admin` (`GET /api/admin/users`) |
| Nova política exige novo aceite | Alterar a **versão** em `/admin`: o aceite é por `(usuário, versão)` |

### Fluxo
1. O usuário faz login (simulado: escolhe um usuário da lista) e o servidor define um cookie de sessão.
2. Logo após o login, a página chama `GET /api/notice`. O serviço verifica: funcionalidade ativa? o usuário já aceitou a versão vigente?
3. Se precisa aceitar, o modal abre (sem botão de fechar). Ao clicar em **"Li e aceito"**, `POST /api/notice/accept` grava o aceite.
4. O aceite é idempotente (`INSERT OR IGNORE` com chave primária `(user_id, policy_version)`), então o modal não volta a aparecer.

## 2. Instalação e execução

Requisito: **Python 3.10+** (já vem no Ubuntu/WSL; no Windows, instale em python.org).

```bash
git clone https://github.com/allysson19/privacy-policy-notice.git
cd privacy-policy-notice
python3 run.py
```

> **Windows:** use `python run.py` (ou `py run.py`) no lugar de `python3 run.py`, e `python -m unittest discover -s tests -v` para os testes.

- Site: http://localhost:8000/
- Painel admin: http://localhost:8000/admin
- Opções: `python3 run.py --port 9000 --db meu.db`
- O banco SQLite (`privacy.db`) e 3 usuários de exemplo são criados automaticamente na primeira execução. Para reiniciar do zero, apague o arquivo `privacy.db`.

## 3. Testes

### Automatizados (12 testes)
```bash
python3 -m unittest discover -s tests -v
```
Cobrem: modal para usuário novo, ocultação após aceite, idempotência, funcionalidade desativada, nova versão exigindo novo aceite, grid do admin, validações, login inválido e fluxo HTTP completo (login → aviso → aceite → admin).

### Roteiro manual
1. Abra `/`, escolha **Ana Souza** e clique em *Entrar* → o modal aparece.
2. Clique em *Li e aceito* → o modal fecha. Clique em *Sair*, entre novamente como Ana → **não aparece** de novo.
3. Abra `/admin` → Ana aparece como **Aceito** (com data/hora), os demais como **Não aceito**.
4. Desmarque *Exibir notificação*, salve, entre como Bruno → nenhum modal.
5. Marque novamente e altere a **versão** para `2.0`, salve → no admin todos voltam a *Não aceito*; Ana vê o modal de novo no próximo login.

### Exemplos via API (curl)
Os exemplos abaixo funcionam em Linux, Mac ou Git Bash (no PowerShell, o `curl` tem outra sintaxe).
```bash
curl -i http://localhost:8000/api/notice                       # 401 (sem login)
curl -c jar -X POST localhost:8000/api/login -d '{"user_id":1}'
curl -b jar localhost:8000/api/notice                          # {"show": true, ...}
curl -b jar -X POST localhost:8000/api/notice/accept
curl -b jar localhost:8000/api/notice                          # {"show": false}
curl localhost:8000/api/admin/users
```

## 4. Estrutura e arquitetura

```
run.py              # ponto de entrada e montagem das dependências
app/
  db.py             # conexão SQLite, schema e repositórios (User/Settings/Acceptance)
  service.py        # regras de negócio (PrivacyNoticeService)
  server.py         # camada HTTP: rotas JSON e páginas estáticas
static/             # index.html (site + modal) e admin.html (config + grid)
tests/              # testes unitários do serviço e testes da API
```

Camadas: **HTTP → Serviço → Repositórios → SQLite**. As regras vivem só no serviço, sem conhecer HTTP ou SQL; os repositórios são injetados (inversão de dependência), o que facilita testes e troca de banco.

### Decisões
- **Aceite por versão da política:** guarda histórico (prova de consentimento) e permite reativar o aviso só mudando a versão.
- **Modal obrigatório:** sem botão de fechar nem fechamento por clique fora.
- **Segurança:** o texto do admin é renderizado com `textContent` (sem XSS); cookie `HttpOnly` + `SameSite=Lax`; SQL parametrizado; erros internos não vazam detalhes.

### Limitações conscientes (demo)
- **Login simulado** e **painel admin sem autenticação**: em produção, usar o login existente do cliente e proteger `/admin` e `/api/admin/*` com perfil de administrador.
- O cookie de sessão apenas guarda o ID do usuário, sem assinatura: em produção, usar a sessão e a autenticação reais da plataforma.
- Não há token CSRF nas requisições POST; o `SameSite=Lax` do cookie mitiga parcialmente.
- Servidor da biblioteca padrão e SQLite: adequados para demonstração.

### Extensões futuras
- **Auditoria:** guardar IP e user agent no aceite (nova coluna em `acceptances`).
- **Vários documentos** (termos de uso, cookies): adicionar `document_type` à chave `(user_id, document_type, version)`.
- **Outros canais:** o `PrivacyNoticeService` é independente de HTTP e pode ser reutilizado por API, CLI ou outro front.
- **Outro banco ou framework:** trocar os repositórios (ex.: PostgreSQL) ou a camada `server.py` (ex.: Flask/FastAPI) sem tocar nas regras.
