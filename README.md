# API de Monitoramento de Energia — Bandeirantes-PR (Copel)

Projeto desenvolvido em Django para registrar, consultar, atualizar e excluir ocorrências e estados de fornecimento de energia elétrica por bairro/setor no município de Bandeirantes-PR, integrado aos dados públicos de monitoramento da Copel (`cdn.copel.com/aneel-informacoes`).

## Como rodar

1. `python -m venv venv`
2. Ative o ambiente virtual:
   - Windows: `venv\Scripts\activate`
   - Linux/macOS: `source venv/bin/activate`
3. `pip install -r requirements.txt`
4. `python manage.py migrate`
5. `python manage.py runserver`

Acesse a página web em `http://127.0.0.1:8000/` ou o painel administrativo em `http://127.0.0.1:8000/admin/`.

### Sincronização com a Copel e dados de teste

A API sincroniza automaticamente os bairros e ocorrências ativas de Bandeirantes-PR nos endpoints da Copel a cada 15 minutos (ou sob demanda pelo botão **"Sincronizar com a Copel agora"** na página / parâmetro `GET /api/ocorrencias/?sincronizar=1`). Também é possível sincronizar via terminal:

- Sincronização única: `python manage.py sincronizar_copel`
- Sincronização contínua a cada 15 minutos: `python manage.py sincronizar_copel --intervalo 900`

O repositório já inclui o banco `db.sqlite3` populado com os bairros de Bandeirantes-PR e o usuário administrador configurado, além do arquivo `dados.json` gerado com `python manage.py dumpdata ocorrencias --indent 2` (que pode ser importado em um banco limpo com `python manage.py loaddata dados.json`).

## Admin

Usuário: `admin`  
Senha: `admin123`

## Rotas da API

| Método | URL | Descrição | Respostas |
|--------|------------------------|---------------------------------------|---------------|
| GET | /api/ocorrencias/ | Lista as ocorrências de energia | 200 |
| POST | /api/ocorrencias/ | Cadastra uma ocorrência | 201, 400 |
| GET | /api/ocorrencias/<id>/ | Busca uma ocorrência pelo id | 200, 404 |
| PUT | /api/ocorrencias/<id>/ | Altera uma ocorrência | 200, 400, 404 |
| DELETE | /api/ocorrencias/<id>/ | Exclui uma ocorrência | 204, 404 |
