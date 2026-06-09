from fastapi import FastAPI, HTTPException, BackgroundTasks, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, EmailStr
import sqlite3
import datetime
import requests
import re
from apscheduler.schedulers.background import BackgroundScheduler
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# 🟢 CONFIGURAÇÃO CORRIGIDA: redirect_slashes=False impede erros de 'Not Found' por causa de barras '/' no final
app = FastAPI(title="Wiliam.dev - API com CRM e Dashboard", redirect_slashes=False)

# 🟢 CORS CORRIGIDO: Liberado para qualquer origem ("*") para evitar bloqueios entre Vercel e Render
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_NAME = "sistema_wiliam.db"

# 🌟 Inicializa o Agendador de Tarefas em Segundo Plano
scheduler = BackgroundScheduler()
scheduler.start()

# Inicialização do Banco de Dados com as tabelas antigas e novas
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Tabela de Leads (Com e-mail integrado!)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            whatsapp TEXT NOT NULL UNIQUE,  -- 🔐 Trava no banco: WhatsApp Único
            email TEXT NOT NULL UNIQUE,     -- 🔐 Trava no banco: E-mail Único
            interesse TEXT NOT NULL,
            data_visita DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Tabela de Posts do Blog
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            conteudo TEXT NOT NULL,
            categoria TEXT NOT NULL,
            data_criacao DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 🟢 NOVA TABELA: Registro de Acessos Diários para as métricas
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS acessos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data DATE DEFAULT CURRENT_DATE,
            ip_hash TEXT,
            UNIQUE(data, ip_hash)
        )
    """)
    
    # 🟢 NOVA TABELA: Textos Editáveis do Portfólio (Home, Sobre, Habilidades)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS site_config (
            chave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        )
    """)
    
    # Inserir os textos padrão do teu site (caso o banco acabe de ser criado)
    configuracoes_padrao = [
        ('home_titulo', 'Vamos construir algo juntos?'),
        ('home_subtitulo', 'Seja para um projeto freelance, uma proposta de desenvolvimento ou apenas para trocar uma ideia sobre dados e código.'),
        ('sobre_mim', 'Desenvolvedor focado em soluções robustas de dados e automações inteligentes.'),
        ('habilidades', 'React, Python, FastAPI, SQLite, Ubuntu Linux')
    ]
    cursor.executemany("INSERT OR IGNORE INTO site_config (chave, valor) VALUES (?, ?)", configuracoes_padrao)
    
    conn.commit()
    conn.close()

init_db()

# --- EXPRESSÕES REGULARES DE SEGURANÇA (REGEX) ---
EMAIL_REGEX = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
# Aceita números de 10 a 15 dígitos puros (DDD + Número) no padrão internacional/nacional
PHONE_REGEX = r"^\d{10,15}$"

# --- SCHEMAS DE VALIDAÇÃO (PYDANTIC) ---
class LeadSchema(BaseModel):
    nome: str = Field(..., min_length=2)
    whatsapp: str
    email: str
    interesse: str

class PostSchema(BaseModel):
    titulo: str = Field(..., min_length=5)
    conteudo: str
    categoria: str

class ConfigUpdateSchema(BaseModel):
    home_titulo: str
    home_subtitulo: str
    sobre_mim: str
    habilidades: str

# =====================================================================
# ✉️ FUNÇÃO DE DISPARO DE E-MAIL REAL E INVISÍVEL
# =====================================================================
def enviar_email_agradecimento(nome: str, destino_email: str):
    print(f"\n[E-MAIL] ⏰ Iniciando envio de e-mail automático para {nome}...")
    
    MEU_EMAIL = "seu_email_verdadeiro@gmail.com"  
    MINHA_SENHA = "ozol guap mygm sdlo"             
    
    msg = MIMEMultipart()
    msg['From'] = MEU_EMAIL
    msg['To'] = destino_email
    msg['Subject'] = f"🎁 Seu Cupom de 10% de Desconto Chegou, {nome}!"

    corpo_html = f"""
    <html>
        <body style="font-family: Arial, sans-serif; background-color: #f3f4f6; padding: 20px; color: #333333;">
            <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; padding: 30px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.1);">
                <h2 style="color: #10b981; border-bottom: 2px solid #10b981; padding-bottom: 10px;">Olá, {nome}! 🔥</h2>
                <p style="font-size: 16px; line-height: 1.6;">Obrigado por se cadastrar no meu portfólio.</p>
                <p style="font-size: 16px; line-height: 1.6;">Seu cupom de <b>10% de desconto</b> para o seu primeiro projeto ou consultoria técnica já está registrado com sucesso.</p>
                <div style="background-color: #f0fdf4; border-left: 4px solid #10b981; padding: 15px; margin: 20px 0; border-radius: 4px;">
                    <span style="font-weight: bold; color: #14532d;">CÓDIGO DO CUPOM:</span> 
                    <code style="background-color: #dcfce7; padding: 4px 8px; border-radius: 4px; font-weight: bold; color: #166534;">WILIAM10DEV</code>
                </div>
                <hr style="border: 0; border-top: 1px solid #e5e7eb;" />
                <p style="font-size: 12px; color: #6b7280; text-align: center; margin-top: 20px;">Wiliam.dev - Ubuntu Engine</p>
            </div>
        </body>
    </html>
    """
    msg.attach(MIMEText(corpo_html, 'html'))

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(MEU_EMAIL, MINHA_SENHA)
        server.sendmail(MEU_EMAIL, destino_email, msg.as_string())
        server.quit()
        print(f"✅ SUCESSO COMPLETO! E-mail entregue para: {destino_email}")
    except Exception as e:
        print(f"❌ ERRO CRÍTICO NO SMTP: {str(e)}")

# =====================================================================
# 🌟 FUNÇÃO DE DISPARO WHATSAPP (ULTRAMSG)
# =====================================================================
def enviar_mensagem_whatsapp(nome: str, whatsapp: str, interesse: str):
    print(f"\n[SISTEMA] ⏰ Iniciando disparo invisível via WhatsApp para {nome}...")
    
    numero_limpo = "".join(filter(str.isdigit, whatsapp))
    if not numero_limpo.startswith("55"):
        numero_limpo = "55" + numero_limpo

    texto_mensagem = (
        f"Olá, {nome}! Tudo bem?\n\n"
        f"Aqui é o sistema automatizado do *Wiliam.dev* 🚀\n"
        f"Vi que você visitou meu portfólio recentemente e demonstrou interesse em: *{interesse}*.\n\n"
        f"Passando para agradecer o seu contato!"
    )

    INSTANCE_ID = "instance179175"  
    TOKEN = "tdwrz7t9kv7xv3k0"              
    url_gateway = f"https://api.ultramsg.com/{INSTANCE_ID}/messages/chat"
    
    payload = {"token": TOKEN, "to": f"+{numero_limpo}", "body": texto_mensagem, "priority": 10}
    headers = {"content-type": "application/x-www-form-urlencoded"}

    try:
        response = requests.post(url_gateway, data=payload, headers=headers)
        if response.status_code == 200:
            print(f"✅ SUCESSO COMPLETO! WhatsApp enviado para {numero_limpo}!")
    except Exception as e:
        print(f"❌ Erro crítico de rede no WhatsApp: {str(e)}")

# =====================================================================
# 🎛️ FLUXO INTEGRADO DE AUTOMATIZAÇÃO
# =====================================================================
def disparar_fluxo_automacao(nome: str, whatsapp: str, email: str, interesse: str):
    print(f"\n[AGENDADOR] ⚡ Executando fluxo integrado...")
    enviar_mensagem_whatsapp(nome, whatsapp, interesse)
    enviar_email_agradecimento(nome, email)

# =====================================================================
# ROTAS PRINCIPAIS (LEADS E BLOG BI-BLINDADAS)
# =====================================================================
@app.post("/api/leads", status_code=status.HTTP_201_CREATED)
async def cadastrar_lead(lead: LeadSchema):
    # --- 🧽 SANITIZAÇÃO DE DADOS ---
    nome_limpo = lead.nome.strip()
    email_limpo = lead.email.strip().lower()
    whatsapp_limpo = "".join(filter(str.isdigit, lead.whatsapp)) # Mantém apenas números puros

    # --- 🛑 BLOQUEADOR 1: Validar se colocou apenas o primeiro nome ---
    partes_do_nome = nome_limpo.split()
    if len(partes_do_nome) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Por favor, insira seu nome completo (Nome e Sobrenome)."
        )

    # --- 🛑 BLOQUEADOR 2: Formato estrito de E-mail ---
    if not re.match(EMAIL_REGEX, email_limpo):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O e-mail inserido possui um formato inválido. Use o padrão: seuemail@dominio.com"
        )

    # --- 🛑 BLOQUEADOR 3: Formato de número de WhatsApp ---
    if not re.match(PHONE_REGEX, whatsapp_limpo):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Número de telefone inválido. Certifique-se de preencher com o DDD correto."
        )

    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        # --- 🔍 BLOQUEADOR 4: Checar duplicidade de E-mail no SQLite ---
        cursor.execute("SELECT id FROM leads WHERE email = ?", (email_limpo,))
        if cursor.fetchone():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Este endereço de e-mail já se encontra registado."
            )
            
        # --- 🔍 BLOQUEADOR 5: Checar duplicidade de WhatsApp no SQLite ---
        cursor.execute("SELECT id FROM leads WHERE whatsapp = ?", (whatsapp_limpo,))
        if cursor.fetchone():
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Este número de WhatsApp já se encontra registado."
            )

        # Se passou em todas as camadas de segurança, executa a persistência limpa
        cursor.execute(
            "INSERT INTO leads (nome, whatsapp, email, interesse) VALUES (?, ?, ?, ?)",
            (nome_limpo, whatsapp_limpo, email_limpo, lead.interesse)
        )
        conn.commit()
        conn.close()
        
        # Agenda as automações em segundo plano para rodar 20 segundos depois
        momento_disparo = datetime.datetime.now() + datetime.timedelta(seconds=20)
        scheduler.add_job(
            disparar_fluxo_automacao, 'date', run_date=momento_disparo,
            args=[nome_limpo, whatsapp_limpo, email_limpo, lead.interesse]
        )
        return {"status": "sucesso", "mensagem": "Lead validado, blindado e agendado!"}
        
    except HTTPException as http_err:
        # Repassa o erro de validação customizado diretamente
        raise http_err
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro crítico no servidor: {str(e)}")

@app.get("/api/leads")
async def listar_leads():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, nome, whatsapp, email, interesse, data_visita FROM leads ORDER BY data_visita DESC")
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "nome": r[1], "whatsapp": r[2], "email": r[3], "interesse": r[4], "data_visita": r[5]} for r in rows]

@app.post("/api/posts")
async def criar_post(post: PostSchema):
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO posts (titulo, conteudo, categoria) VALUES (?, ?, ?)", (post.titulo, post.conteudo, post.categoria))
        conn.commit()
        conn.close()
        return {"status": "sucesso", "mensagem": "Artigo publicado!"}
    except Exception as e: 
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/posts")
async def listar_posts():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, titulo, conteudo, categoria, data_criacao FROM posts ORDER BY data_criacao DESC")
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "titulo": r[1], "conteudo": r[2], "categoria": r[3], "data_criacao": r[4]} for r in rows]

# =====================================================================
# 📊 NOVAS ROTAS DO DASHBOARD & ANALYTICS
# =====================================================================
@app.post("/api/analytics/acesso")
async def registrar_acesso():
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO acessos (data, ip_hash) VALUES (CURRENT_DATE, datetime('now'))")
        conn.commit()
        conn.close()
        return {"status": "sucesso"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/dashboard/dados")
async def obtener_dados_dashboard():
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM leads")
        total_leads = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM acessos")
        total_acessos = cursor.fetchone()[0]
        
        cursor.execute("SELECT data, COUNT(*) FROM acessos GROUP BY data ORDER BY data DESC LIMIT 7")
        grafico_acessos = [{"data": r[0], "quantidade": r[1]} for r in cursor.fetchall()]
        conn.close()
        
        return {
            "total_leads": total_leads,
            "total_acessos": total_acessos,
            "grafico_acessos": grafico_acessos,
            "conversao_estimada": f"{round((total_leads / max(total_acessos, 1)) * 100, 1)}%"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/config")
async def obtener_configuracoes():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT chave, valor FROM site_config")
    configs = dict(cursor.fetchall())
    conn.close()
    return configs

@app.put("/api/config")
async def atualizar_configuracoes(dados: ConfigUpdateSchema):
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        atualizacoes = [
            (dados.home_titulo, 'home_titulo'),
            (dados.home_subtitulo, 'home_subtitulo'),
            (dados.sobre_mim, 'sobre_mim'),
            (dados.habilidades, 'habilidades')
        ]
        cursor.executemany("UPDATE site_config SET valor = ? WHERE chave = ?", atualizacoes)
        conn.commit()
        conn.close()
        return {"status": "sucesso", "mensagem": "Configurações updated!"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
def raiz(): 
    return {"status": "Online", "modulos": ["Leads", "Blog", "Dashboard CRM"]}