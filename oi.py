# -*- coding: utf-8 -*-

"""
CINEGLOT PRO - Versão 4.3.3 (Correção Final de Indentação)
Um player de vídeo offline e de alta performance, projetado para ser a ferramenta
definitiva no aprendizado de inglês através de filmes e séries.

Autor: Sua IA Assistente, Gemini
Data: 15 de Novembro de 2025

MELHORIAS (v4.3.3):
- [CORREÇÃO CRÍTICA] Corrigido um 'IndentationError' na função de atualização
  do dashboard de progresso que impedia o programa de iniciar.
"""

import sys; import os; import re; import sqlite3; import vlc; import pysrt; import pyttsx3; import math; import json; import tempfile; import threading; import warnings; import time
from datetime import datetime, timedelta

# Silenciar avisos de depreciação do SQLite (Python 3.12+)
warnings.filterwarnings('ignore', category=DeprecationWarning)
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QFileDialog, QListWidget, QLabel, QSlider, QFrame, QMenu, QDialog, QSplitter, QListWidgetItem, QMessageBox, QTextEdit, QGroupBox, QLineEdit, QInputDialog, QProgressBar, QCheckBox, QScrollArea, QGridLayout, QComboBox, QColorDialog, QGraphicsOpacityEffect, QSpinBox)
from PyQt6.QtGui import (QAction, QColor, QFont, QPalette, QShortcut, QKeySequence, QIcon, QPixmap, QPainter, QMovie)
from PyQt6.QtCore import Qt, QTimer, QTime, QPropertyAnimation, QEasingCurve, QRect, QSize

# ==============================================================================
# 1. GERENCIAMENTO DO BANCO DE DADOS
# ==============================================================================
class DatabaseManager:
    # ... (O código do DatabaseManager permanece inalterado)
    def __init__(self, db_name="cineglot_pro_data.db"): self.conn = sqlite3.connect(db_name); self.cursor = self.conn.cursor(); self._create_or_update_tables(); self._populate_initial_dictionary()
    def _create_or_update_tables(self):
        self.cursor.execute("CREATE TABLE IF NOT EXISTS word_colors (project_name TEXT NOT NULL, word TEXT NOT NULL, color TEXT NOT NULL, PRIMARY KEY (project_name, word))")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS dictionary (word TEXT PRIMARY KEY, translation TEXT NOT NULL, notes TEXT)")
        self.cursor.execute("""CREATE TABLE IF NOT EXISTS srs_items (id INTEGER PRIMARY KEY AUTOINCREMENT, sentence_en TEXT NOT NULL, sentence_pt TEXT NOT NULL, target_word TEXT NOT NULL, due_date DATE NOT NULL, interval REAL NOT NULL DEFAULT 0.0, ease_factor REAL NOT NULL DEFAULT 2.5, lapses INTEGER NOT NULL DEFAULT 0, UNIQUE(sentence_en, target_word))""")
        try:
            self.cursor.execute("ALTER TABLE srs_items ADD COLUMN consecutive_correct INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        try:
            self.cursor.execute("ALTER TABLE srs_items ADD COLUMN project_name TEXT NOT NULL DEFAULT 'global'")
        except sqlite3.OperationalError:
            pass
        # Colunas para áudio original (timestamps e caminho do vídeo)
        try:
            self.cursor.execute("ALTER TABLE srs_items ADD COLUMN start_time INTEGER")
        except sqlite3.OperationalError:
            pass
        try:
            self.cursor.execute("ALTER TABLE srs_items ADD COLUMN end_time INTEGER")
        except sqlite3.OperationalError:
            pass
        try:
            self.cursor.execute("ALTER TABLE srs_items ADD COLUMN video_path TEXT")
        except sqlite3.OperationalError:
            pass
        # Nível de domínio: 0=EN→PT, 1=PT→EN, 2=Ditado
        try:
            self.cursor.execute("ALTER TABLE srs_items ADD COLUMN mastery_level INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        # Contador de acertos no nível atual (para progredir de nível)
        try:
            self.cursor.execute("ALTER TABLE srs_items ADD COLUMN level_streak INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_srs_project_due ON srs_items(project_name, due_date)")
        self.cursor.execute("CREATE INDEX IF NOT EXISTS idx_srs_project_word ON srs_items(project_name, target_word)")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        # Tabelas para filmes e séries
        self.cursor.execute("""CREATE TABLE IF NOT EXISTS media_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            category TEXT DEFAULT 'movie',
            cover_path TEXT,
            video_path TEXT,
            subtitle_en_path TEXT,
            subtitle_pt_path TEXT,
            last_position INTEGER DEFAULT 0,
            last_watched DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
        # Adicionar coluna category se não existir
        try:
            self.cursor.execute("ALTER TABLE media_items ADD COLUMN category TEXT DEFAULT 'movie'")
        except sqlite3.OperationalError:
            pass
        self.cursor.execute("""CREATE TABLE IF NOT EXISTS series_seasons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            media_id INTEGER NOT NULL,
            season_number INTEGER NOT NULL,
            directory_path TEXT NOT NULL,
            FOREIGN KEY (media_id) REFERENCES media_items(id) ON DELETE CASCADE,
            UNIQUE(media_id, season_number)
        )""")
        self.cursor.execute("""CREATE TABLE IF NOT EXISTS series_episodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            season_id INTEGER NOT NULL,
            episode_number INTEGER NOT NULL,
            video_path TEXT NOT NULL,
            subtitle_en_path TEXT,
            subtitle_pt_path TEXT,
            last_position INTEGER DEFAULT 0,
            FOREIGN KEY (season_id) REFERENCES series_seasons(id) ON DELETE CASCADE,
            UNIQUE(season_id, episode_number)
        )""")
        # Tabela para salvar progresso de sessões de estudo
        # Tabela para rastrear dias de estudo (calendário/streak)
        self.cursor.execute("""CREATE TABLE IF NOT EXISTS study_days (
            date DATE PRIMARY KEY,
            minutes_studied INTEGER DEFAULT 0,
            subtitles_mastered INTEGER DEFAULT 0,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
        self.cursor.execute("""CREATE TABLE IF NOT EXISTS study_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT NOT NULL,
            session_data TEXT NOT NULL,
            mastered_indices TEXT,
            current_session_index INTEGER DEFAULT 0,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(project_name)
        )""")
        self.conn.commit()
    def add_to_srs(self, sentence_en, sentence_pt, target_word, project_name, start_time=None, end_time=None, video_path=None):
        project = project_name or 'global'
        self.cursor.execute("SELECT id FROM srs_items WHERE sentence_en=? AND target_word=? AND project_name=?", (sentence_en, target_word, project))
        if not self.cursor.fetchone():
            self.cursor.execute(
                "INSERT INTO srs_items (sentence_en, sentence_pt, target_word, due_date, project_name, start_time, end_time, video_path) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (sentence_en, sentence_pt, target_word, datetime.now().date(), project, start_time, end_time, video_path)
            )
            self.conn.commit()
            return True
        return False
    def get_review_cards(self, limit, project_name):
        project = project_name or 'global'
        self.cursor.execute(
            "SELECT id, sentence_en, sentence_pt, target_word, interval, ease_factor, lapses, consecutive_correct, start_time, end_time, video_path, mastery_level, level_streak "
            "FROM srs_items WHERE project_name=? AND due_date <= ? ORDER BY interval ASC, due_date ASC LIMIT ?",
            (project, datetime.now().date(), limit)
        )
        return self.cursor.fetchall()
    
    def get_review_cards_grouped(self, limit, project_name):
        """Retorna cards agrupados por legenda, com todas as palavras marcadas."""
        project = project_name or 'global'
        # Buscar legendas únicas que têm revisão pendente
        self.cursor.execute("""
            SELECT DISTINCT sentence_en, sentence_pt, start_time, end_time, video_path,
                   MIN(mastery_level) as min_level
            FROM srs_items 
            WHERE project_name=? AND due_date <= ?
            GROUP BY sentence_en
            ORDER BY MIN(interval) ASC, MIN(due_date) ASC
            LIMIT ?
        """, (project, datetime.now().date(), limit))
        sentences = self.cursor.fetchall()
        
        grouped_cards = []
        for sentence in sentences:
            sentence_en, sentence_pt, start_time, end_time, video_path, min_level = sentence
            # Buscar todas as palavras marcadas nesta legenda
            self.cursor.execute("""
                SELECT id, target_word, interval, ease_factor, lapses, consecutive_correct, mastery_level, level_streak
                FROM srs_items 
                WHERE project_name=? AND sentence_en=? AND due_date <= ?
            """, (project, sentence_en, datetime.now().date()))
            words_data = self.cursor.fetchall()
            
            grouped_cards.append({
                'sentence_en': sentence_en,
                'sentence_pt': sentence_pt,
                'start_time': start_time,
                'end_time': end_time,
                'video_path': video_path,
                'words': words_data,  # Lista de (id, word, interval, ease, lapses, consecutive, mastery_level, level_streak)
                'min_level': min_level
            })
        
        return grouped_cards
    
    def update_srs_card_with_level(self, card_id, grade, interval, ease_factor, lapses, consecutive_correct, mastery_level, level_streak):
        """Atualiza card com suporte a níveis de maestria."""
        if grade == 1:  # Errou
            lapses += 1
            new_interval = 0
            new_ease = max(1.3, ease_factor - 0.2)
            new_consecutive_correct = 0
            new_level_streak = 0  # Reset streak ao errar
            new_mastery_level = mastery_level  # Mantém no mesmo nível
        else:
            new_consecutive_correct = consecutive_correct + 1
            new_level_streak = level_streak + 1
            
            # Progredir de nível após 3 acertos consecutivos no nível
            new_mastery_level = mastery_level
            if new_level_streak >= 3 and mastery_level < 2:
                new_mastery_level = mastery_level + 1
                new_level_streak = 0  # Reset para o novo nível
            
            if interval == 0:
                new_interval = 1 / (24*60) if grade == 2 else (10 / (24*60) if grade == 3 else 4.0)
            else:
                new_interval = interval * ease_factor * (1 if grade==2 else (1.2 if grade==3 else 1.5))
            new_ease = max(1.3, ease_factor + (0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02)))
        
        if lapses >= 8:
            new_interval = 1.0
        
        new_due_date = datetime.now() + timedelta(days=new_interval)
        self.cursor.execute(
            "UPDATE srs_items SET interval=?, ease_factor=?, lapses=?, due_date=?, consecutive_correct=?, mastery_level=?, level_streak=? WHERE id=?",
            (new_interval, new_ease, lapses, new_due_date.date(), new_consecutive_correct, new_mastery_level, new_level_streak, card_id)
        )
        self.conn.commit()
        return new_mastery_level > mastery_level  # Retorna True se subiu de nível
    
    def update_srs_card(self, card_id, grade, interval, ease_factor, lapses, consecutive_correct):
        if grade == 1: lapses += 1; new_interval = 0; new_ease = max(1.3, ease_factor - 0.2); new_consecutive_correct = 0
        else:
            new_consecutive_correct = consecutive_correct + 1
            if interval == 0: new_interval = 1 / (24*60) if grade == 2 else (10 / (24*60) if grade == 3 else 4.0)
            else: new_interval = interval * ease_factor * (1 if grade==2 else (1.2 if grade==3 else 1.5))
            new_ease = max(1.3, ease_factor + (0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02)))
        if lapses >= 8: new_interval = 1.0
        new_due_date = datetime.now() + timedelta(days=new_interval)
        self.cursor.execute("UPDATE srs_items SET interval=?, ease_factor=?, lapses=?, due_date=?, consecutive_correct=? WHERE id=?", (new_interval, new_ease, lapses, new_due_date.date(), new_consecutive_correct, card_id)); self.conn.commit()
    def _populate_initial_dictionary(self):
        # Sempre sincronizar dicionário do arquivo com o banco (CORREÇÃO: permitir atualização)
        try:
            from dictionary_data import EXTENSIVE_DICTIONARY
            # Contar palavras antes
            count_before = self.cursor.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0]
            # Adicionar todas as palavras do arquivo (INSERT OR IGNORE não sobrescreve existentes)
            # Mas vamos usar INSERT OR REPLACE para atualizar palavras existentes com novas traduções
            self.cursor.executemany("INSERT OR REPLACE INTO dictionary (word, translation, notes) VALUES (?, ?, ?)", EXTENSIVE_DICTIONARY)
            self.conn.commit()
            count_after = self.cursor.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0]
            added = count_after - count_before
            if added > 0:
                print(f"Dicionário local sincronizado: {added} palavras novas adicionadas. Total: {count_after} palavras.")
            elif count_before == 0:
                print(f"Dicionário local carregado: {len(EXTENSIVE_DICTIONARY)} palavras.")
            else:
                print(f"Dicionário local atualizado: {len(EXTENSIVE_DICTIONARY)} palavras sincronizadas. Total: {count_after} palavras.")
        except ImportError:
            # Fallback: dicionário básico se arquivo não existir
            if self.cursor.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0] == 0:
                initial_vocabulary = [('effortlessly', 'sem esforço', 'Algo feito com aparente facilidade.'), ('breathtaking', 'de tirar o fôlego', 'Extremamente belo ou surpreendente.'), ('resilience', 'resiliência', 'A capacidade de se recuperar rapidamente de dificuldades.'), ('ubiquitous', 'onipresente', 'Que parece estar em todos os lugares.'), ('ephemeral', 'efêmero', 'Que dura por um tempo muito curto.'), ('serendipity', 'serendipidade', 'Encontrar algo bom por acaso.'), ('eloquent', 'eloquente', 'Fluente ou persuasivo ao falar ou escrever.'), ('nostalgia', 'nostalgia', 'Um sentimento de saudade sentimental pelo passado.')]
                self.cursor.executemany("INSERT OR IGNORE INTO dictionary (word, translation, notes) VALUES (?, ?, ?)", initial_vocabulary)
                self.conn.commit()
    def get_all_dictionary_words(self): self.cursor.execute("SELECT word FROM dictionary ORDER BY word ASC"); return [row[0] for row in self.cursor.fetchall()]
    def add_or_update_dictionary_word(self, word, translation, notes):
        clean_word = word.lower().strip();
        if not clean_word: return
        self.cursor.execute("INSERT INTO dictionary (word, translation, notes) VALUES (?, ?, ?) ON CONFLICT(word) DO UPDATE SET translation=excluded.translation, notes=excluded.notes", (clean_word, translation, notes)); self.conn.commit()
    def delete_dictionary_word(self, word): clean_word = word.lower().strip(); self.cursor.execute("DELETE FROM srs_items WHERE target_word=?", (clean_word,)); self.cursor.execute("DELETE FROM dictionary WHERE word=?", (clean_word,)); self.conn.commit()
    def set_word_color(self, project_name, word, color):
        if not word: return
        self.cursor.execute("INSERT INTO word_colors (project_name, word, color) VALUES (?, ?, ?) ON CONFLICT(project_name, word) DO UPDATE SET color=excluded.color", (project_name, word, color)); self.conn.commit()
    def get_word_colors_for_project(self, project_name): self.cursor.execute("SELECT word, color FROM word_colors WHERE project_name=?", (project_name,)); return dict(self.cursor.fetchall())
    def get_translation(self, word): self.cursor.execute("SELECT translation, notes FROM dictionary WHERE word=?", (word,)); return self.cursor.fetchone()
    def save_setting(self, key, value): self.cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value))); self.conn.commit()
    def load_setting(self, key, default=None): result = self.cursor.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone(); return result[0] if result else default
    # Métodos para gerenciar filmes e séries
    def add_media_item(self, name, media_type, cover_path=None, video_path=None, subtitle_en_path=None, subtitle_pt_path=None, category='movie'):
        self.cursor.execute("""INSERT INTO media_items (name, type, category, cover_path, video_path, subtitle_en_path, subtitle_pt_path) 
            VALUES (?, ?, ?, ?, ?, ?, ?)""", (name, media_type, category, cover_path, video_path, subtitle_en_path, subtitle_pt_path))
        self.conn.commit(); return self.cursor.lastrowid
    def get_all_media_items(self): 
        self.cursor.execute("SELECT id, name, type, category, cover_path, video_path, last_position, last_watched FROM media_items ORDER BY last_watched DESC, name ASC")
        return self.cursor.fetchall()
    def get_media_item(self, media_id): 
        self.cursor.execute("SELECT id, name, type, category, cover_path, video_path, subtitle_en_path, subtitle_pt_path, last_position FROM media_items WHERE id=?", (media_id,))
        return self.cursor.fetchone()
    def update_media_item(self, media_id, name=None, cover_path=None, video_path=None, subtitle_en_path=None, subtitle_pt_path=None, category=None):
        """Atualiza informações de um item de mídia."""
        updates = []
        params = []
        if name: updates.append("name=?"); params.append(name)
        if cover_path: updates.append("cover_path=?"); params.append(cover_path)
        if video_path: updates.append("video_path=?"); params.append(video_path)
        if subtitle_en_path: updates.append("subtitle_en_path=?"); params.append(subtitle_en_path)
        if subtitle_pt_path: updates.append("subtitle_pt_path=?"); params.append(subtitle_pt_path)
        if category: updates.append("category=?"); params.append(category)
        if updates:
            params.append(media_id)
            query = f"UPDATE media_items SET {', '.join(updates)} WHERE id=?"
            self.cursor.execute(query, params)
            self.conn.commit()
    def update_media_last_position(self, media_id, position): self.cursor.execute("UPDATE media_items SET last_position=?, last_watched=CURRENT_TIMESTAMP WHERE id=?", (position, media_id)); self.conn.commit()
    def add_series_season(self, media_id, season_number, directory_path): self.cursor.execute("INSERT OR REPLACE INTO series_seasons (media_id, season_number, directory_path) VALUES (?, ?, ?)", (media_id, season_number, directory_path)); self.conn.commit(); return self.cursor.lastrowid
    def get_series_seasons(self, media_id): self.cursor.execute("SELECT id, season_number, directory_path FROM series_seasons WHERE media_id=? ORDER BY season_number ASC", (media_id,)); return self.cursor.fetchall()
    def add_series_episode(self, season_id, episode_number, video_path, subtitle_en_path=None, subtitle_pt_path=None):
        self.cursor.execute("""INSERT OR REPLACE INTO series_episodes (season_id, episode_number, video_path, subtitle_en_path, subtitle_pt_path) 
            VALUES (?, ?, ?, ?, ?)""", (season_id, episode_number, video_path, subtitle_en_path, subtitle_pt_path))
        self.conn.commit(); return self.cursor.lastrowid
    def get_series_episodes(self, season_id): self.cursor.execute("SELECT id, episode_number, video_path, subtitle_en_path, subtitle_pt_path, last_position FROM series_episodes WHERE season_id=? ORDER BY episode_number ASC", (season_id,)); return self.cursor.fetchall()
    def update_episode_last_position(self, episode_id, position): self.cursor.execute("UPDATE series_episodes SET last_position=? WHERE id=?", (position, episode_id)); self.conn.commit()
    def update_episode_subtitles(self, episode_id, subtitle_en_path=None, subtitle_pt_path=None):
        """Atualiza as legendas de um episódio."""
        updates = []
        params = []
        if subtitle_en_path is not None: updates.append("subtitle_en_path=?"); params.append(subtitle_en_path)
        if subtitle_pt_path is not None: updates.append("subtitle_pt_path=?"); params.append(subtitle_pt_path)
        if updates:
            params.append(episode_id)
            query = f"UPDATE series_episodes SET {', '.join(updates)} WHERE id=?"
            self.cursor.execute(query, params)
            self.conn.commit()
    def delete_media_item(self, media_id): self.cursor.execute("DELETE FROM media_items WHERE id=?", (media_id,)); self.conn.commit()
    # Métodos para salvar/carregar progresso de sessões
    def save_study_progress(self, project_name, session_data, mastered_indices, current_session_index):
        import json
        session_json = json.dumps(session_data, default=str)
        mastered_json = json.dumps(list(mastered_indices) if isinstance(mastered_indices, set) else mastered_indices)
        self.cursor.execute("""INSERT OR REPLACE INTO study_progress 
            (project_name, session_data, mastered_indices, current_session_index, last_updated) 
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)""", 
            (project_name, session_json, mastered_json, current_session_index))
        self.conn.commit()
    def load_study_progress(self, project_name):
        import json
        result = self.cursor.execute("SELECT session_data, mastered_indices, current_session_index FROM study_progress WHERE project_name=?", (project_name,)).fetchone()
        if result:
            try:
                session_data = json.loads(result[0])
                mastered_indices = set(json.loads(result[1])) if result[1] else set()
                current_session_index = result[2] if result[2] is not None else 0
                return session_data, mastered_indices, current_session_index
            except (json.JSONDecodeError, TypeError):
                return None, set(), 0
        return None, set(), 0
    
    # Métodos para rastrear dias de estudo (calendário/streak)
    def record_study_day(self, date=None, minutes_studied=0, subtitles_mastered=0):
        """Registra um dia de estudo."""
        if date is None:
            date = datetime.now().date()
        self.cursor.execute("""INSERT OR REPLACE INTO study_days 
            (date, minutes_studied, subtitles_mastered, last_updated) 
            VALUES (?, 
                COALESCE((SELECT minutes_studied FROM study_days WHERE date=?), 0) + ?,
                COALESCE((SELECT subtitles_mastered FROM study_days WHERE date=?), 0) + ?,
                CURRENT_TIMESTAMP)""",
            (date, date, minutes_studied, date, subtitles_mastered))
        self.conn.commit()
    
    def get_study_days(self, days=30):
        """Retorna os dias de estudo dos últimos N dias."""
        from datetime import timedelta
        start_date = datetime.now().date() - timedelta(days=days-1)
        result = self.cursor.execute("""
            SELECT date, minutes_studied, subtitles_mastered 
            FROM study_days 
            WHERE date >= ? 
            ORDER BY date ASC
        """, (start_date,)).fetchall()
        return {row[0]: {'minutes': row[1], 'subtitles': row[2]} for row in result}
    
    def get_current_streak(self):
        """Calcula a sequência atual de dias estudados."""
        from datetime import timedelta
        today = datetime.now().date()
        streak = 0
        current_date = today
        
        while True:
            result = self.cursor.execute("SELECT 1 FROM study_days WHERE date=? AND (minutes_studied > 0 OR subtitles_mastered > 0)", (current_date,)).fetchone()
            if result:
                streak += 1
                current_date -= timedelta(days=1)
            else:
                break
        
        return streak
    
    def get_longest_streak(self):
        """Retorna a maior sequência de dias estudados."""
        result = self.cursor.execute("""
            SELECT date FROM study_days 
            WHERE minutes_studied > 0 OR subtitles_mastered > 0
            ORDER BY date ASC
        """).fetchall()
        
        if not result:
            return 0
        
        dates = [row[0] for row in result]
        if isinstance(dates[0], str):
            from datetime import datetime as dt
            dates = [dt.strptime(d, '%Y-%m-%d').date() if isinstance(d, str) else d for d in dates]
        
        longest = 1
        current = 1
        for i in range(1, len(dates)):
            from datetime import timedelta
            if dates[i] - dates[i-1] == timedelta(days=1):
                current += 1
                longest = max(longest, current)
            else:
                current = 1
        
        return longest
    
    def close(self): self.conn.close()

# ... (DictionaryManagerDialog, NotificationLabel, e SrsDialog são inalterados)

# ==============================================================================
# 2. DIÁLOGOS (SRS, GERENCIADOR DE DICIONÁRIO)
# ==============================================================================
class SrsDialog(QDialog):
    """Diálogo de revisão com 3 modos: EN→PT, PT→EN, Ditado. Cards agrupados por legenda."""
    
    MODE_EN_TO_PT = 0  # Entender: ver inglês, responder português
    MODE_PT_TO_EN = 1  # Produzir: ver português, responder inglês
    MODE_DICTATION = 2  # Ditado: ouvir áudio, escrever frase
    
    def __init__(self, db_manager, word_colors_ref, project_name, parent=None, subtitles_pt=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.word_colors_ref = word_colors_ref
        self.project_name = project_name
        self.subtitles_pt = subtitles_pt
        self.grouped_cards = []
        self.current_card_index = -1
        self.is_answer_shown = False
        
        self.daily_limit = int(self.db_manager.load_setting('daily_review_limit', 20))
        self.setWindowTitle("Cineglot Pro - Revisão Inteligente")
        self.setMinimumSize(800, 500)
        self.resize(1000, 700)  # Tamanho inicial maior
        self.layout = QVBoxLayout(self)
        self.layout.setSpacing(10)
        
        # Inicializar VLC para reprodução de áudio
        self.vlc_instance = vlc.Instance('--no-video')
        self.audio_player = self.vlc_instance.media_player_new()
        self._audio_start_time = 0
        self._audio_end_time = 0
        self._audio_is_playing = False
        
        self._audio_poll_timer = QTimer(self)
        self._audio_poll_timer.setInterval(50)
        self._audio_poll_timer.timeout.connect(self._poll_audio_position)
        
        # Header com informações do modo atual - compacto
        header_widget = QWidget()
        header_widget.setFixedHeight(40)  # Altura fixa para o header
        header_layout = QHBoxLayout(header_widget)
        header_layout.setContentsMargins(5, 5, 5, 5)
        self.mode_label = QLabel("📖 Modo: EN → PT (Entender)")
        self.mode_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #1DB954; padding: 5px 10px; background: rgba(29, 185, 84, 0.1); border-radius: 6px;")
        self.progress_label = QLabel("Card 0/0")
        self.progress_label.setStyleSheet("font-size: 12px; color: #888;")
        header_layout.addWidget(self.mode_label)
        header_layout.addStretch()
        header_layout.addWidget(self.progress_label)
        self.layout.addWidget(header_widget)
        
        # Área principal do card (pergunta) - compacta
        self.front_side = QTextEdit()
        self.front_side.setReadOnly(True)
        self.front_side.setFont(QFont("Arial", 18))
        self.front_side.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.front_side.setStyleSheet("background: rgba(30,30,30,0.9); border-radius: 12px; padding: 15px;")
        self.front_side.setFixedHeight(100)  # Altura fixa para a pergunta
        
        # Área da resposta - maior e com scroll
        self.back_side = QTextEdit()
        self.back_side.setReadOnly(True)
        self.back_side.setFont(QFont("Arial", 14))
        self.back_side.setStyleSheet("background: rgba(40,40,40,0.9); border-radius: 12px; padding: 15px;")
        self.back_side.hide()
        
        # Campo de entrada para modo ditado
        self.dictation_input = QLineEdit()
        self.dictation_input.setPlaceholderText("✍️ Digite o que você ouviu...")
        self.dictation_input.setFont(QFont("Arial", 18))
        self.dictation_input.setStyleSheet("padding: 15px; border-radius: 10px; background: rgba(50,50,50,0.9); border: 2px solid #555;")
        self.dictation_input.returnPressed.connect(self._check_dictation)
        self.dictation_input.hide()
        
        # Botão de áudio
        audio_layout = QHBoxLayout()
        self.btn_play_audio = QPushButton("🔊 Ouvir Áudio Original")
        self.btn_play_audio.setStyleSheet("""
            QPushButton {
                background-color: #1DB954;
                color: white;
                border: none;
                padding: 15px 30px;
                font-size: 15px;
                font-weight: bold;
                border-radius: 25px;
                min-width: 220px;
            }
            QPushButton:hover { background-color: #1ed760; }
            QPushButton:pressed { background-color: #169c46; }
            QPushButton:disabled { background-color: #555; color: #888; }
        """)
        self.btn_play_audio.clicked.connect(self._play_original_audio)
        self.btn_play_audio.setCursor(Qt.CursorShape.PointingHandCursor)
        audio_layout.addStretch()
        audio_layout.addWidget(self.btn_play_audio)
        audio_layout.addStretch()
        
        # Botão mostrar resposta
        self.btn_show_answer = QPushButton("👁️ Mostrar Resposta")
        self.btn_show_answer.setStyleSheet("padding: 12px 24px; font-size: 14px; font-weight: bold; border-radius: 8px;")
        self.btn_show_answer.clicked.connect(self._show_answer)
        
        # Botões de resposta
        answer_buttons_layout = QHBoxLayout()
        self.btn_again = QPushButton("❌ Errei")
        self.btn_hard = QPushButton("😓 Difícil")
        self.btn_good = QPushButton("👍 Bom")
        self.btn_easy = QPushButton("🚀 Fácil")
        
        btn_styles = [
            ("background: #e74c3c;", self.btn_again),
            ("background: #f39c12;", self.btn_hard),
            ("background: #3498db;", self.btn_good),
            ("background: #27ae60;", self.btn_easy)
        ]
        for style, btn in btn_styles:
            btn.setStyleSheet(f"{style} color: white; padding: 15px 20px; font-size: 13px; font-weight: bold; border-radius: 10px; min-width: 100px;")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
        
        self.btn_again.clicked.connect(lambda: self._grade_card(1))
        self.btn_hard.clicked.connect(lambda: self._grade_card(2))
        self.btn_good.clicked.connect(lambda: self._grade_card(3))
        self.btn_easy.clicked.connect(lambda: self._grade_card(4))
        
        for btn in [self.btn_again, self.btn_hard, self.btn_good, self.btn_easy]:
            answer_buttons_layout.addWidget(btn)
        
        self.answer_buttons_widget = QWidget()
        self.answer_buttons_widget.setLayout(answer_buttons_layout)
        self.answer_buttons_widget.hide()
        
        # Montar layout
        self.layout.addWidget(self.front_side)  # Pergunta com altura fixa
        self.layout.addLayout(audio_layout)
        self.layout.addWidget(self.dictation_input)
        self.layout.addWidget(self.back_side, 1)  # Resposta expande para preencher
        self.layout.addWidget(self.btn_show_answer)
        self.layout.addWidget(self.answer_buttons_widget)
        
        self.load_cards()
    
    def _format_sentence_with_words(self, sentence, words_data):
        """Formata a frase destacando TODAS as palavras marcadas."""
        formatted = sentence
        for word_info in words_data:
            word = word_info[1]  # target_word
            color = self.word_colors_ref.get(word, 'yellow')
            # Usar regex para substituir a palavra mantendo case
            pattern = re.compile(re.escape(word), re.IGNORECASE)
            formatted = pattern.sub(f"<span style='color:{color}; font-weight:bold; text-decoration:underline;'>{word}</span>", formatted)
        return formatted
    
    def _find_translation_for_sentence(self, sentence_en, card):
        """Tenta encontrar a tradução em português para uma frase."""
        # Tentar buscar das legendas PT carregadas no player principal
        if self.subtitles_pt:
            try:
                # Buscar pelo timestamp
                start_time = card.get('start_time')
                if start_time:
                    for sub_pt in self.subtitles_pt:
                        if hasattr(sub_pt, 'start') and hasattr(sub_pt, 'end'):
                            # Verificar se o timestamp está dentro do range desta legenda
                            if sub_pt.start.ordinal <= start_time <= sub_pt.end.ordinal:
                                if sub_pt.text_without_tags and sub_pt.text_without_tags.strip():
                                    return sub_pt.text_without_tags
                
                # Se não encontrou pelo timestamp, tentar encontrar pelo índice
                # Procurar a legenda EN correspondente para pegar seu índice
                for i, sub_en in enumerate(getattr(self.parent(), 'subtitles_en', []) or []):
                    if hasattr(sub_en, 'text_without_tags') and sub_en.text_without_tags == sentence_en:
                        if i < len(self.subtitles_pt):
                            sub_pt = self.subtitles_pt[i]
                            if sub_pt.text_without_tags and sub_pt.text_without_tags.strip():
                                return sub_pt.text_without_tags
            except Exception as e:
                print(f"Erro ao buscar tradução: {e}")
        
        return None
    
    def _get_words_meanings(self, words_data):
        """Busca os significados das palavras marcadas no dicionário local."""
        meanings_html = ""
        
        for word_info in words_data:
            word = word_info[1]  # target_word
            color = self.word_colors_ref.get(word, 'yellow')
            
            # Buscar tradução no dicionário
            translation_data = self.db_manager.get_translation(word)
            
            if translation_data:
                translation, notes = translation_data
                meanings_html += f"<div style='margin-bottom: 10px; padding: 8px; background: rgba(255,255,255,0.05); border-radius: 6px; border-left: 3px solid {color};'>"
                meanings_html += f"<b style='color:{color};'>{word}</b>"
                if translation and translation != "[Tradução Pendente]":
                    meanings_html += f" → <span style='color:#ddd;'>{translation}</span>"
                else:
                    meanings_html += f" → <span style='color:#888; font-style:italic;'>Sem tradução</span>"
                if notes and notes.strip() and notes != "Adicionado automaticamente.":
                    meanings_html += f"<br><small style='color:#888;'>📝 {notes}</small>"
                meanings_html += "</div>"
            else:
                # Palavra não está no dicionário
                meanings_html += f"<div style='margin-bottom: 10px; padding: 8px; background: rgba(255,255,255,0.05); border-radius: 6px; border-left: 3px solid {color};'>"
                meanings_html += f"<b style='color:{color};'>{word}</b>"
                meanings_html += f" → <span style='color:#888; font-style:italic;'>Não encontrado no dicionário</span>"
                meanings_html += "</div>"
        
        return meanings_html
    
    def _play_original_audio(self):
        """Reproduz o áudio original da cena."""
        if self.current_card_index < 0 or self.current_card_index >= len(self.grouped_cards):
            return
        
        card = self.grouped_cards[self.current_card_index]
        start_time = card.get('start_time')
        end_time = card.get('end_time')
        video_path = card.get('video_path')
        
        if not video_path or not os.path.exists(video_path) or not start_time or not end_time:
            self._show_audio_unavailable()
            return
        
        self._audio_start_time = int(start_time)
        self._audio_end_time = int(end_time)
        
        try:
            self._stop_audio()
            media = self.vlc_instance.media_new(video_path)
            media.add_option(f':start-time={self._audio_start_time / 1000.0}')
            media.add_option(f':stop-time={self._audio_end_time / 1000.0}')
            self.audio_player.set_media(media)
            self.audio_player.play()
            self._audio_is_playing = True
            self._audio_poll_timer.start()
            self._update_play_button()
        except Exception as e:
            print(f"Erro ao reproduzir áudio: {e}")
            self._show_audio_unavailable()
    
    def _update_play_button(self):
        if self._audio_is_playing:
            self.btn_play_audio.setEnabled(True)
            self.btn_play_audio.setText("⏹️ Parar Áudio")
            try: self.btn_play_audio.clicked.disconnect()
            except: pass
            self.btn_play_audio.clicked.connect(self._stop_audio)
    
    def _poll_audio_position(self):
        if not self._audio_is_playing:
            self._audio_poll_timer.stop()
            return
        if not self.audio_player.is_playing():
            self._finish_audio_playback()
            return
        if self.audio_player.get_time() >= self._audio_end_time:
            self._finish_audio_playback()
    
    def _finish_audio_playback(self):
        self._audio_is_playing = False
        self._audio_poll_timer.stop()
        self.audio_player.stop()
        self.btn_play_audio.setText("🔊 Ouvir Áudio Original")
        self.btn_play_audio.setEnabled(True)
        try: self.btn_play_audio.clicked.disconnect()
        except: pass
        self.btn_play_audio.clicked.connect(self._play_original_audio)
    
    def _stop_audio(self):
        self._audio_is_playing = False
        self._audio_poll_timer.stop()
        try: self.audio_player.stop()
        except: pass
        self.btn_play_audio.setText("🔊 Ouvir Áudio Original")
        self.btn_play_audio.setEnabled(True)
        try: self.btn_play_audio.clicked.disconnect()
        except: pass
        self.btn_play_audio.clicked.connect(self._play_original_audio)
    
    def _show_audio_unavailable(self):
        self.btn_play_audio.setText("🔇 Áudio não disponível")
        self.btn_play_audio.setEnabled(False)
        QTimer.singleShot(2000, lambda: self.btn_play_audio.setText("🔊 Ouvir Áudio Original") or self.btn_play_audio.setEnabled(True))
    
    def _update_audio_button(self):
        if self.current_card_index < 0 or self.current_card_index >= len(self.grouped_cards):
            self.btn_play_audio.setEnabled(False)
            return
        card = self.grouped_cards[self.current_card_index]
        has_audio = (card.get('start_time') and card.get('end_time') and 
                     card.get('video_path') and os.path.exists(str(card.get('video_path', ''))))
        self.btn_play_audio.setEnabled(has_audio)
        self.btn_play_audio.setText("🔊 Ouvir Áudio Original" if has_audio else "🔇 Áudio não disponível")
    
    def closeEvent(self, event):
        self._stop_audio()
        self._audio_poll_timer.stop()
        try: self.audio_player.release()
        except: pass
        super().closeEvent(event)
    
    def load_cards(self):
        """Carrega cards agrupados por legenda."""
        self.grouped_cards = self.db_manager.get_review_cards_grouped(self.daily_limit, self.project_name)
        
        if not self.grouped_cards:
            total_pending = len(self.db_manager.get_review_cards(9999, self.project_name))
            self.front_side.setText(f"🎉 Você está em dia!\n\n({total_pending} cartões agendados para os próximos dias)")
            self.btn_show_answer.hide()
            self.answer_buttons_widget.hide()
            self.btn_play_audio.hide()
            self.mode_label.setText("✅ Revisão completa!")
        else:
            self.current_card_index = 0
            self._display_next_card()
    
    def _display_next_card(self):
        """Exibe o próximo card com base no nível de maestria."""
        self._stop_audio()
        
        if self.current_card_index >= len(self.grouped_cards):
            self.front_side.setText("🎉 Revisão concluída por hoje!\n\nParabéns pelo seu esforço!")
            self.back_side.hide()
            self.btn_show_answer.hide()
            self.answer_buttons_widget.hide()
            self.btn_play_audio.hide()
            self.dictation_input.hide()
            self.mode_label.setText("✅ Sessão finalizada!")
            return
        
        card = self.grouped_cards[self.current_card_index]
        current_mode = card.get('min_level', 0)
        
        self.is_answer_shown = False
        self.back_side.hide()
        self.dictation_input.hide()
        self.btn_show_answer.show()
        self.answer_buttons_widget.hide()
        self.btn_play_audio.show()
        self._update_audio_button()
        
        # Atualizar label de progresso
        self.progress_label.setText(f"Card {self.current_card_index + 1}/{len(self.grouped_cards)}")
        
        sentence_en = card['sentence_en']
        sentence_pt = card['sentence_pt']
        words_data = card['words']
        
        if current_mode == self.MODE_EN_TO_PT:
            # Modo EN → PT: Mostra inglês com palavras destacadas
            self.mode_label.setText("📖 Modo: EN → PT (Entender)")
            self.mode_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #3498db; padding: 8px; background: rgba(52, 152, 219, 0.1); border-radius: 8px;")
            formatted = self._format_sentence_with_words(sentence_en, words_data)
            self.front_side.setHtml(f"<center style='font-size:22px;'>{formatted}</center>")
            
        elif current_mode == self.MODE_PT_TO_EN:
            # Modo PT → EN: Mostra português, resposta é inglês
            self.mode_label.setText("✍️ Modo: PT → EN (Produzir)")
            self.mode_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #9b59b6; padding: 8px; background: rgba(155, 89, 182, 0.1); border-radius: 8px;")
            # Tentar buscar tradução se não disponível
            display_pt = sentence_pt
            if (not display_pt or 
                display_pt == "[Tradução não disponível - Carregue a legenda em português]" or
                not display_pt.strip()):
                display_pt = self._find_translation_for_sentence(sentence_en, card)
            if not display_pt or not display_pt.strip():
                display_pt = "(Tradução não disponível - use o áudio)"
            self.front_side.setHtml(f"<center style='font-size:22px;'>{display_pt}</center>")
            
        else:  # MODE_DICTATION
            # Modo Ditado: Esconde tudo, mostra input
            self.mode_label.setText("🎧 Modo: Ditado (Mestre)")
            self.mode_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #e74c3c; padding: 8px; background: rgba(231, 76, 60, 0.1); border-radius: 8px;")
            self.front_side.setHtml("<center style='font-size:20px; color:#888;'>🎧 Ouça o áudio e digite a frase completa</center>")
            self.dictation_input.show()
            self.dictation_input.clear()
            self.dictation_input.setFocus()
            self.btn_show_answer.setText("💡 Ver Resposta")
    
    def _show_answer(self):
        """Mostra a resposta baseada no modo atual."""
        self.is_answer_shown = True
        card = self.grouped_cards[self.current_card_index]
        current_mode = card.get('min_level', 0)
        
        sentence_en = card['sentence_en']
        sentence_pt = card['sentence_pt']
        words_data = card['words']
        
        # Se não tem tradução, tentar buscar das legendas carregadas
        if (not sentence_pt or 
            sentence_pt == "[Tradução não disponível - Carregue a legenda em português]" or
            not sentence_pt.strip()):
            sentence_pt = self._find_translation_for_sentence(sentence_en, card)
        
        # Buscar significados das palavras destacadas do dicionário
        word_meanings = self._get_words_meanings(words_data)
        
        if current_mode == self.MODE_EN_TO_PT:
            # Resposta: tradução em português + significados das palavras
            display_pt = sentence_pt if sentence_pt else "Tradução não disponível"
            html_content = f"<center style='font-size:18px;'>{display_pt}</center>"
            if word_meanings:
                html_content += "<br><hr style='border-color:#444; margin: 15px 0;'>"
                html_content += "<div style='text-align:left; padding: 10px;'>"
                html_content += "<b style='color:#1DB954;'>📚 Vocabulário:</b><br><br>"
                html_content += word_meanings
                html_content += "</div>"
            self.back_side.setHtml(html_content)
        elif current_mode == self.MODE_PT_TO_EN:
            # Resposta: frase em inglês com palavras destacadas + significados
            formatted = self._format_sentence_with_words(sentence_en, words_data)
            html_content = f"<center style='font-size:18px;'>{formatted}</center>"
            if word_meanings:
                html_content += "<br><hr style='border-color:#444; margin: 15px 0;'>"
                html_content += "<div style='text-align:left; padding: 10px;'>"
                html_content += "<b style='color:#1DB954;'>📚 Vocabulário:</b><br><br>"
                html_content += word_meanings
                html_content += "</div>"
            self.back_side.setHtml(html_content)
        else:  # MODE_DICTATION
            # Resposta: frase correta + significados
            formatted = self._format_sentence_with_words(sentence_en, words_data)
            html_content = f"<center><b>Resposta correta:</b><br><br>{formatted}</center>"
            if word_meanings:
                html_content += "<br><hr style='border-color:#444; margin: 15px 0;'>"
                html_content += "<div style='text-align:left; padding: 10px;'>"
                html_content += "<b style='color:#1DB954;'>📚 Vocabulário:</b><br><br>"
                html_content += word_meanings
                html_content += "</div>"
            self.back_side.setHtml(html_content)
        
        self.back_side.show()
        self.btn_show_answer.hide()
        self.answer_buttons_widget.show()
        self._update_button_labels()
    
    def _check_dictation(self):
        """Verifica a resposta do ditado."""
        if self.current_card_index < 0 or self.current_card_index >= len(self.grouped_cards):
            return
        
        card = self.grouped_cards[self.current_card_index]
        user_answer = self.dictation_input.text().strip().lower()
        correct_answer = card['sentence_en'].lower()
        
        # Remover pontuação para comparação
        import string
        user_clean = ''.join(c for c in user_answer if c not in string.punctuation)
        correct_clean = ''.join(c for c in correct_answer if c not in string.punctuation)
        
        # Calcular similaridade simples
        user_words = set(user_clean.split())
        correct_words = set(correct_clean.split())
        
        if user_words == correct_words:
            self.dictation_input.setStyleSheet("padding: 15px; border-radius: 10px; background: rgba(39, 174, 96, 0.3); border: 2px solid #27ae60;")
            QTimer.singleShot(500, lambda: self._grade_card(4))  # Fácil
        else:
            self.dictation_input.setStyleSheet("padding: 15px; border-radius: 10px; background: rgba(231, 76, 60, 0.3); border: 2px solid #e74c3c;")
            self._show_answer()
    
    def _format_interval(self, days):
        minutes = days * 24 * 60
        if minutes < 1: return "<1 min"
        if minutes < 60: return f"~{math.ceil(minutes)} min"
        if days < 30: return f"~{math.ceil(days)}d"
        elif days < 365: return f"~{math.ceil(days/30)}m"
        else: return f"~{math.ceil(days/365)}a"
    
    def _update_button_labels(self):
        """Atualiza os labels dos botões com intervalos."""
        if not self.grouped_cards or self.current_card_index >= len(self.grouped_cards):
            return
        card = self.grouped_cards[self.current_card_index]
        # Usar o primeiro word_data para calcular intervalos
        if card['words']:
            word_info = card['words'][0]
            interval, ease = word_info[2], word_info[3]
        else:
            interval, ease = 0, 2.5
        
        self.btn_again.setText(f"❌ Errei\n<10 min")
        if interval == 0:
            self.btn_hard.setText(f"😓 Difícil\n<1 min")
            self.btn_good.setText(f"👍 Bom\n<10 min")
            self.btn_easy.setText(f"🚀 Fácil\n4d")
        else:
            self.btn_hard.setText(f"😓 Difícil\n{self._format_interval(interval * 1.2)}")
            self.btn_good.setText(f"👍 Bom\n{self._format_interval(interval * ease)}")
            self.btn_easy.setText(f"🚀 Fácil\n{self._format_interval(interval * ease * 1.5)}")
    
    def _grade_card(self, grade):
        """Avalia o card e atualiza TODAS as palavras da legenda."""
        if self.current_card_index >= len(self.grouped_cards):
            return
        
        card = self.grouped_cards[self.current_card_index]
        level_up_occurred = False
        
        # Atualizar cada palavra do card
        for word_info in card['words']:
            card_id = word_info[0]
            target_word = word_info[1]
            interval = word_info[2]
            ease_factor = word_info[3]
            lapses = word_info[4]
            consecutive_correct = word_info[5]
            mastery_level = word_info[6] if len(word_info) > 6 else 0
            level_streak = word_info[7] if len(word_info) > 7 else 0
            
            # Atualizar card com nível
            leveled_up = self.db_manager.update_srs_card_with_level(
                card_id, grade, interval, ease_factor, lapses, 
                consecutive_correct, mastery_level, level_streak
            )
            if leveled_up:
                level_up_occurred = True
            
            # Atualizar cores das palavras
            current_color = self.word_colors_ref.get(target_word)
            new_consecutive = consecutive_correct + 1 if grade >= 3 else 0
            
            if new_consecutive >= 5 and current_color == 'yellow':
                self.db_manager.set_word_color(self.project_name, target_word, 'lightgreen')
                self.word_colors_ref[target_word] = 'lightgreen'
            elif new_consecutive >= 3 and current_color == 'red':
                self.db_manager.set_word_color(self.project_name, target_word, 'yellow')
                self.word_colors_ref[target_word] = 'yellow'
        
        # Notificar sobre subida de nível
        if level_up_occurred and self.parent():
            new_level = card.get('min_level', 0) + 1
            level_names = {1: "PT → EN (Produzir)", 2: "Ditado (Mestre)"}
            if new_level in level_names:
                self.parent()._show_notification(f"🎯 Nível desbloqueado: {level_names[new_level]}")
        
        # Resetar estilo do input de ditado
        self.dictation_input.setStyleSheet("padding: 15px; border-radius: 10px; background: rgba(50,50,50,0.9); border: 2px solid #555;")
        
        self.current_card_index += 1
        self._display_next_card()

class DictionaryManagerDialog(QDialog):
    # ... (Código inalterado)
    def __init__(self, db_manager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager; self.setWindowTitle("Gerenciador de Dicionário"); self.setMinimumSize(800, 600)
        main_layout = QHBoxLayout(self); splitter = QSplitter(Qt.Orientation.Horizontal)
        word_list_layout = QVBoxLayout(); self.word_list = QListWidget(); self.word_list.itemClicked.connect(self._load_word_details)
        word_list_layout.addWidget(QLabel("Palavras:")); word_list_layout.addWidget(self.word_list)
        word_list_panel = QWidget(); word_list_panel.setLayout(word_list_layout); splitter.addWidget(word_list_panel)
        editor_layout = QVBoxLayout(); self.word_input = QLineEdit(); self.translation_input = QLineEdit(); self.notes_input = QTextEdit()
        self.word_input.setPlaceholderText("Palavra em Inglês"); self.translation_input.setPlaceholderText("Tradução em Português");
        for widget in [QLabel("Palavra:"), self.word_input, QLabel("Tradução:"), self.translation_input, QLabel("Anotações:"), self.notes_input]: editor_layout.addWidget(widget)
        btn_layout = QHBoxLayout(); self.btn_new = QPushButton("Novo"); self.btn_save = QPushButton("Salvar"); self.btn_delete = QPushButton("Excluir")
        self.btn_new.clicked.connect(self._clear_fields); self.btn_save.clicked.connect(self._save_word); self.btn_delete.clicked.connect(self._delete_word)
        for btn in [self.btn_new, self.btn_save, self.btn_delete]: btn_layout.addWidget(btn)
        editor_layout.addLayout(btn_layout); editor_panel = QWidget(); editor_panel.setLayout(editor_layout); splitter.addWidget(editor_panel)
        main_layout.addWidget(splitter); self._refresh_word_list()
    def _refresh_word_list(self): self.word_list.clear(); words = self.db_manager.get_all_dictionary_words(); self.word_list.addItems(words)
    def _load_word_details(self, item):
        word = item.text(); data = self.db_manager.get_translation(word)
        if data: self.word_input.setText(word); self.translation_input.setText(data[0]); self.notes_input.setText(data[1])
    def _clear_fields(self): self.word_list.clearSelection(); self.word_input.clear(); self.translation_input.clear(); self.notes_input.clear(); self.word_input.setFocus()
    def _save_word(self):
        word = self.word_input.text(); translation = self.translation_input.text()
        if not word or not translation: QMessageBox.warning(self, "Aviso", "Os campos 'Palavra' e 'Tradução' são obrigatórios."); return
        notes = self.notes_input.toPlainText(); self.db_manager.add_or_update_dictionary_word(word, translation, notes)
        self._refresh_word_list(); QMessageBox.information(self, "Sucesso", f"Palavra '{word}' salva.")
    def _delete_word(self):
        if not self.word_list.currentItem(): QMessageBox.warning(self, "Aviso", "Selecione uma palavra para excluir."); return
        word = self.word_list.currentItem().text()
        reply = QMessageBox.question(self, "Confirmar Exclusão", f"Tem certeza que deseja excluir a palavra '{word}'? Esta ação não pode ser desfeita.")
        if reply == QMessageBox.StandardButton.Yes: self.db_manager.delete_dictionary_word(word); self._clear_fields(); self._refresh_word_list()

# ==============================================================================
# 3. DIÁLOGO DE CONFIGURAÇÕES
# ==============================================================================
class SettingsDialog(QDialog):
    """Diálogo de configurações de legendas."""
    def __init__(self, db_manager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.setWindowTitle("Configurações de Legendas")
        self.setMinimumSize(500, 600)
        layout = QVBoxLayout(self)
        
        # Tamanho das legendas
        size_group = QGroupBox("Tamanho das Legendas")
        size_layout = QVBoxLayout()
        
        # Tamanho EN
        en_size_layout = QHBoxLayout()
        en_size_layout.addWidget(QLabel("Legenda EN:"))
        self.en_size_spin = QSlider(Qt.Orientation.Horizontal)
        self.en_size_spin.setMinimum(10)
        self.en_size_spin.setMaximum(50)
        self.en_size_spin.setValue(int(self.db_manager.load_setting('subtitle_en_size', 22)))
        self.en_size_label = QLabel(f"{self.en_size_spin.value()}px")
        self.en_size_spin.valueChanged.connect(lambda v: self.en_size_label.setText(f"{v}px"))
        en_size_layout.addWidget(self.en_size_spin)
        en_size_layout.addWidget(self.en_size_label)
        size_layout.addLayout(en_size_layout)
        
        # Tamanho PT
        pt_size_layout = QHBoxLayout()
        pt_size_layout.addWidget(QLabel("Legenda PT:"))
        self.pt_size_spin = QSlider(Qt.Orientation.Horizontal)
        self.pt_size_spin.setMinimum(10)
        self.pt_size_spin.setMaximum(50)
        self.pt_size_spin.setValue(int(self.db_manager.load_setting('subtitle_pt_size', 18)))
        self.pt_size_label = QLabel(f"{self.pt_size_spin.value()}px")
        self.pt_size_spin.valueChanged.connect(lambda v: self.pt_size_label.setText(f"{v}px"))
        pt_size_layout.addWidget(self.pt_size_spin)
        pt_size_layout.addWidget(self.pt_size_label)
        size_layout.addLayout(pt_size_layout)
        
        size_group.setLayout(size_layout)
        layout.addWidget(size_group)
        
        # Cores das legendas
        color_group = QGroupBox("Cores das Legendas")
        color_layout = QVBoxLayout()
        
        # Cor EN
        en_color_layout = QHBoxLayout()
        en_color_layout.addWidget(QLabel("Cor EN:"))
        self.en_color_btn = QPushButton()
        en_color_str = self.db_manager.load_setting('subtitle_en_color', 'white')
        self.en_color = QColor(en_color_str)
        self._update_color_button(self.en_color_btn, self.en_color)
        self.en_color_btn.clicked.connect(lambda: self._choose_color('en'))
        en_color_layout.addWidget(self.en_color_btn)
        en_color_layout.addStretch()
        color_layout.addLayout(en_color_layout)
        
        # Cor PT
        pt_color_layout = QHBoxLayout()
        pt_color_layout.addWidget(QLabel("Cor PT:"))
        self.pt_color_btn = QPushButton()
        pt_color_str = self.db_manager.load_setting('subtitle_pt_color', 'white')
        self.pt_color = QColor(pt_color_str)
        self._update_color_button(self.pt_color_btn, self.pt_color)
        self.pt_color_btn.clicked.connect(lambda: self._choose_color('pt'))
        pt_color_layout.addWidget(self.pt_color_btn)
        pt_color_layout.addStretch()
        color_layout.addLayout(pt_color_layout)
        
        color_group.setLayout(color_layout)
        layout.addWidget(color_group)
        
        # Visibilidade
        visibility_group = QGroupBox("Visibilidade")
        visibility_layout = QVBoxLayout()
        self.show_both_check = QCheckBox("Mostrar ambas as legendas")
        self.show_both_check.setChecked(self.db_manager.load_setting('show_both_subtitles', 'true') == 'true')
        visibility_layout.addWidget(self.show_both_check)
        visibility_group.setLayout(visibility_layout)
        layout.addWidget(visibility_group)
        
        # Posição
        position_group = QGroupBox("Posição das Legendas")
        position_layout = QVBoxLayout()
        self.position_combo = QComboBox()
        self.position_combo.addItems(["Topo", "Meio", "Baixo"])
        position_str = self.db_manager.load_setting('subtitle_position', 'bottom')
        position_map = {'top': 0, 'middle': 1, 'bottom': 2}
        self.position_combo.setCurrentIndex(position_map.get(position_str, 2))
        position_layout.addWidget(QLabel("Posição:"))
        position_layout.addWidget(self.position_combo)
        position_group.setLayout(position_layout)
        layout.addWidget(position_group)
        
        # Background das legendas
        bg_group = QGroupBox("Background das Legendas")
        bg_layout = QVBoxLayout()
        
        # Remover background
        self.remove_bg_check = QCheckBox("Remover background")
        self.remove_bg_check.setChecked(self.db_manager.load_setting('subtitle_remove_bg', 'false') == 'true')
        bg_layout.addWidget(self.remove_bg_check)
        
        # Cor do background
        bg_color_layout = QHBoxLayout()
        bg_color_layout.addWidget(QLabel("Cor do Background:"))
        self.bg_color_btn = QPushButton()
        bg_color_str = self.db_manager.load_setting('subtitle_bg_color', 'rgba(0,0,0,100)')
        # Converter rgba string para QColor
        if bg_color_str.startswith('rgba'):
            # Extrair valores de rgba(0,0,0,100)
            import re
            match = re.search(r'rgba\((\d+),(\d+),(\d+),(\d+)\)', bg_color_str)
            if match:
                r, g, b, a = map(int, match.groups())
                self.bg_color = QColor(r, g, b, a)
            else:
                self.bg_color = QColor(0, 0, 0, 100)
        else:
            self.bg_color = QColor(bg_color_str)
        self._update_color_button(self.bg_color_btn, self.bg_color)
        self.bg_color_btn.clicked.connect(self._choose_bg_color)
        bg_color_layout.addWidget(self.bg_color_btn)
        bg_color_layout.addStretch()
        bg_layout.addLayout(bg_color_layout)
        
        bg_group.setLayout(bg_layout)
        layout.addWidget(bg_group)
        
        # Voz TTS
        tts_group = QGroupBox("🔊 Voz do Text-to-Speech")
        tts_layout = QVBoxLayout()
        
        # Modo: Online ou Offline
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("Modo:"))
        self.tts_mode_combo = QComboBox()
        self.tts_mode_combo.addItems(["🌐 Online (Vozes Naturais/IA)", "📴 Offline (Vozes do Windows)"])
        saved_mode = self.db_manager.load_setting('tts_mode', 'online')
        self.tts_mode_combo.setCurrentIndex(0 if saved_mode == 'online' else 1)
        self.tts_mode_combo.currentIndexChanged.connect(self._update_tts_voice_list)
        mode_layout.addWidget(self.tts_mode_combo)
        mode_layout.addStretch()
        tts_layout.addLayout(mode_layout)
        
        # Separador
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setStyleSheet("color: #444;")
        tts_layout.addWidget(separator)
        
        # Lista de vozes disponíveis
        tts_layout.addWidget(QLabel("Selecione a voz:"))
        self.tts_voice_combo = QComboBox()
        self.tts_voices_data = []
        self.tts_online_voices = [
            ("en-US-AriaNeural", "🇺🇸 Aria (Feminina, Natural)"),
            ("en-US-GuyNeural", "🇺🇸 Guy (Masculina, Natural)"),
            ("en-US-JennyNeural", "🇺🇸 Jenny (Feminina, Amigável)"),
            ("en-US-ChristopherNeural", "🇺🇸 Christopher (Masculina, Profissional)"),
            ("en-US-EricNeural", "🇺🇸 Eric (Masculina, Casual)"),
            ("en-US-MichelleNeural", "🇺🇸 Michelle (Feminina, Profissional)"),
            ("en-US-RogerNeural", "🇺🇸 Roger (Masculina, Séria)"),
            ("en-US-SteffanNeural", "🇺🇸 Steffan (Masculina, Natural)"),
            ("en-GB-SoniaNeural", "🇬🇧 Sonia (Feminina, Britânica)"),
            ("en-GB-RyanNeural", "🇬🇧 Ryan (Masculina, Britânico)"),
            ("en-AU-NatashaNeural", "🇦🇺 Natasha (Feminina, Australiana)"),
            ("en-AU-WilliamNeural", "🇦🇺 William (Masculina, Australiano)"),
        ]
        
        # Carregar vozes offline
        self.tts_offline_voices = []
        try:
            import win32com.client
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            voices = speaker.GetVoices()
            for i in range(voices.Count):
                voice = voices.Item(i)
                voice_desc = voice.GetDescription()
                self.tts_offline_voices.append((voice_desc, f"💻 {voice_desc}"))
        except:
            self.tts_offline_voices = [("default", "💻 Voz Padrão do Sistema")]
        
        tts_layout.addWidget(self.tts_voice_combo)
        
        # Botão de teste
        test_layout = QHBoxLayout()
        btn_test_voice = QPushButton("🔊 Testar Voz")
        btn_test_voice.clicked.connect(self._test_tts_voice)
        test_layout.addWidget(btn_test_voice)
        test_layout.addStretch()
        tts_layout.addLayout(test_layout)
        
        # Dicas - CRIAR ANTES de chamar update
        self.tts_tip_label = QLabel()
        self.tts_tip_label.setWordWrap(True)
        self.tts_tip_label.setStyleSheet("color: #888; font-size: 11px; margin-top: 10px; padding: 8px; background: #2a2a2a; border-radius: 5px;")
        tts_layout.addWidget(self.tts_tip_label)
        
        # AGORA atualizar lista (depois que tts_tip_label foi criado)
        self._update_tts_voice_list()
        
        # Carregar voz salva
        saved_voice = self.db_manager.load_setting('tts_voice', '')
        if saved_voice:
            for i in range(self.tts_voice_combo.count()):
                if saved_voice in self.tts_voice_combo.itemText(i) or saved_voice in str(self.tts_voices_data[i] if i < len(self.tts_voices_data) else ""):
                    self.tts_voice_combo.setCurrentIndex(i)
                    break
        
        tts_group.setLayout(tts_layout)
        layout.addWidget(tts_group)
        
        # Offsets de tempo das legendas
        offset_group = QGroupBox("Ajuste de Tempo das Legendas")
        offset_layout = QVBoxLayout()
        
        # Start Offset
        start_offset_layout = QHBoxLayout()
        start_offset_layout.addWidget(QLabel("Start Offset (ms):"))
        self.start_offset_spin = QSpinBox()
        self.start_offset_spin.setMinimum(-5000)
        self.start_offset_spin.setMaximum(5000)
        self.start_offset_spin.setValue(int(self.db_manager.load_setting('subtitle_start_offset', 0)))
        self.start_offset_spin.setSuffix(" ms")
        start_offset_layout.addWidget(self.start_offset_spin)
        start_offset_layout.addStretch()
        offset_layout.addLayout(start_offset_layout)
        
        # End Offset
        end_offset_layout = QHBoxLayout()
        end_offset_layout.addWidget(QLabel("End Offset (ms):"))
        self.end_offset_spin = QSpinBox()
        self.end_offset_spin.setMinimum(-5000)
        self.end_offset_spin.setMaximum(5000)
        self.end_offset_spin.setValue(int(self.db_manager.load_setting('subtitle_end_offset', 0)))
        self.end_offset_spin.setSuffix(" ms")
        end_offset_layout.addWidget(self.end_offset_spin)
        end_offset_layout.addStretch()
        offset_layout.addLayout(end_offset_layout)
        
        offset_group.setLayout(offset_layout)
        layout.addWidget(offset_group)
        
        # Botões
        buttons_layout = QHBoxLayout()
        btn_save = QPushButton("Salvar")
        btn_save.clicked.connect(self._save_settings)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        buttons_layout.addStretch()
        buttons_layout.addWidget(btn_save)
        buttons_layout.addWidget(btn_cancel)
        layout.addLayout(buttons_layout)
    
    def _choose_color(self, lang):
        color = QColorDialog.getColor(self.en_color if lang == 'en' else self.pt_color, self)
        if color.isValid():
            if lang == 'en':
                self.en_color = color
                self._update_color_button(self.en_color_btn, color)
            else:
                self.pt_color = color
                self._update_color_button(self.pt_color_btn, color)
    
    def _choose_bg_color(self):
        color = QColorDialog.getColor(self.bg_color, self)
        if color.isValid():
            self.bg_color = color
            self._update_color_button(self.bg_color_btn, color)
    
    def _update_color_button(self, btn, color):
        btn.setStyleSheet(f"background-color: {color.name()}; border: 1px solid #333; min-width: 60px; min-height: 30px;")
        btn.setText(color.name())
    
    def _update_tts_voice_list(self):
        """Atualiza a lista de vozes baseado no modo selecionado."""
        self.tts_voice_combo.clear()
        self.tts_voices_data = []
        
        is_online = self.tts_mode_combo.currentIndex() == 0
        
        if is_online:
            for voice_id, voice_name in self.tts_online_voices:
                self.tts_voice_combo.addItem(voice_name)
                self.tts_voices_data.append(voice_id)
        else:
            for voice_id, voice_name in self.tts_offline_voices:
                self.tts_voice_combo.addItem(voice_name)
                self.tts_voices_data.append(voice_id)
        
        self._update_tts_tip()
    
    def _update_tts_tip(self):
        """Atualiza a dica baseada no modo."""
        is_online = self.tts_mode_combo.currentIndex() == 0
        if is_online:
            self.tts_tip_label.setText(
                "🌐 <b>Modo Online:</b> Usa vozes neurais da Microsoft (Edge TTS).<br>"
                "✅ Vozes muito naturais, quase idênticas à IA<br>"
                "⚠️ Requer conexão com internet"
            )
        else:
            self.tts_tip_label.setText(
                "📴 <b>Modo Offline:</b> Usa vozes do Windows (SAPI).<br>"
                "✅ Funciona sem internet<br>"
                "💡 Para vozes melhores, baixe mais no Windows"
            )
    
    def _test_tts_voice(self):
        """Testa a voz TTS selecionada."""
        is_online = self.tts_mode_combo.currentIndex() == 0
        voice_index = self.tts_voice_combo.currentIndex()
        test_text = "Hello! This is a test of the selected voice. How does it sound?"
        
        if voice_index < 0 or voice_index >= len(self.tts_voices_data):
            return
        
        voice_id = self.tts_voices_data[voice_index]
        
        if is_online:
            # Testar voz online (edge-tts) com CACHE
            def speak_online():
                try:
                    import subprocess
                    import os
                    import vlc
                    import time
                    import hashlib
                    
                    # Criar pasta de cache
                    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'audio_cache')
                    os.makedirs(cache_dir, exist_ok=True)
                    
                    # Hash do texto + voz
                    text_hash = hashlib.md5(f"{test_text}_{voice_id}".encode()).hexdigest()
                    cache_path = os.path.join(cache_dir, f"{text_hash}.mp3")
                    
                    # Verificar cache
                    if not os.path.exists(cache_path):
                        # Baixar
                        subprocess.run(
                            ['edge-tts', '--voice', voice_id, '--text', test_text, '--write-media', cache_path],
                            capture_output=True,
                            timeout=15,
                            creationflags=subprocess.CREATE_NO_WINDOW
                        )
                    
                    # Tocar
                    if os.path.exists(cache_path):
                        player = vlc.MediaPlayer(cache_path)
                        player.play()
                        time.sleep(0.1)
                        while player.is_playing():
                            time.sleep(0.05)
                        player.stop()
                        player.release()
                    
                except Exception as e:
                    print(f"Erro ao testar voz online: {e}")
            
            import threading
            thread = threading.Thread(target=speak_online, daemon=True)
            thread.start()
        else:
            # Testar voz offline (SAPI)
            def speak_offline():
                try:
                    import win32com.client
                    speaker = win32com.client.Dispatch("SAPI.SpVoice")
                    voices = speaker.GetVoices()
                    for i in range(voices.Count):
                        if voice_id in voices.Item(i).GetDescription():
                            speaker.Voice = voices.Item(i)
                            break
                    speaker.Speak(test_text)
                except Exception as e:
                    print(f"Erro ao testar voz offline: {e}")
            
            import threading
            thread = threading.Thread(target=speak_offline, daemon=True)
            thread.start()
    
    def _save_settings(self):
        # Salvar configurações
        self.db_manager.save_setting('subtitle_en_size', str(self.en_size_spin.value()))
        self.db_manager.save_setting('subtitle_pt_size', str(self.pt_size_spin.value()))
        self.db_manager.save_setting('subtitle_en_color', self.en_color.name())
        self.db_manager.save_setting('subtitle_pt_color', self.pt_color.name())
        self.db_manager.save_setting('show_both_subtitles', 'true' if self.show_both_check.isChecked() else 'false')
        position_map = {0: 'top', 1: 'middle', 2: 'bottom'}
        self.db_manager.save_setting('subtitle_position', position_map[self.position_combo.currentIndex()])
        # Background
        self.db_manager.save_setting('subtitle_remove_bg', 'true' if self.remove_bg_check.isChecked() else 'false')
        bg_color_str = f"rgba({self.bg_color.red()},{self.bg_color.green()},{self.bg_color.blue()},{self.bg_color.alpha()})"
        self.db_manager.save_setting('subtitle_bg_color', bg_color_str)
        # Offsets de tempo
        self.db_manager.save_setting('subtitle_start_offset', str(self.start_offset_spin.value()))
        self.db_manager.save_setting('subtitle_end_offset', str(self.end_offset_spin.value()))
        # Voz TTS - salvar modo e voz
        tts_mode = 'online' if self.tts_mode_combo.currentIndex() == 0 else 'offline'
        self.db_manager.save_setting('tts_mode', tts_mode)
        voice_index = self.tts_voice_combo.currentIndex()
        if voice_index >= 0 and voice_index < len(self.tts_voices_data):
            self.db_manager.save_setting('tts_voice', self.tts_voices_data[voice_index])
        QMessageBox.information(self, "Sucesso", "Configurações salvas!")
        self.accept()

# ==============================================================================
# 4. WIDGET DE NOTIFICAÇÃO
# ==============================================================================
class NotificationLabel(QLabel):
    """Label de notificação com animações suaves (MELHORIA 4)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # Estilo moderno com sombra e bordas arredondadas
        self.setStyleSheet("""
            background-color: rgba(20, 20, 20, 240); 
            color: white; 
            padding: 12px 20px; 
            border-radius: 10px; 
            font-weight: bold;
            font-size: 14px;
            border: 1px solid rgba(229, 9, 20, 150);
        """)
        self.hide()
    
    def show_message(self, message, duration=2500):
        """Mostra mensagem com animação de fade-in (MELHORIA 4)."""
        self.setText(message)
        self.adjustSize()
        if not self.parent():
            return
        parent_rect = self.parent().geometry()
        self.move(
            int(parent_rect.x() + (parent_rect.width() - self.width()) / 2),
            parent_rect.y() + parent_rect.height() - 100
        )
        # Animação de fade-in suave
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(400)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.show()
        self.anim.start()
        QTimer.singleShot(duration, self.hide_smoothly)
    
    def hide_smoothly(self):
        """Esconde mensagem com animação de fade-out (MELHORIA 4)."""
        self.anim_out = QPropertyAnimation(self, b"windowOpacity")
        self.anim_out.setDuration(300)
        self.anim_out.setStartValue(1.0)
        self.anim_out.setEndValue(0.0)
        self.anim_out.finished.connect(self.hide)
        self.anim_out.setEasingCurve(QEasingCurve.Type.InCubic)
        self.anim_out.start()

# ==============================================================================
# 3.5. DIÁLOGO PARA ADICIONAR FILME/SÉRIE
# ==============================================================================
class AddMediaDialog(QDialog):
    def __init__(self, db_manager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.media_id = None
        self.setWindowTitle("Adicionar Filme ou Série")
        self.setMinimumSize(600, 500)
        layout = QVBoxLayout(self)
        
        # Tipo de mídia
        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("Tipo:"))
        self.type_combo = QComboBox()
        self.type_combo.addItems(["Filme", "Série"])
        self.type_combo.currentTextChanged.connect(self._on_type_changed)
        type_layout.addWidget(self.type_combo)
        layout.addLayout(type_layout)
        
        # Categoria (MELHORIA 3)
        category_layout = QHBoxLayout()
        category_layout.addWidget(QLabel("Categoria:"))
        self.category_combo = QComboBox()
        self.category_combo.addItems(["Filme", "Série", "Desenho", "Anime"])
        category_layout.addWidget(self.category_combo)
        layout.addLayout(category_layout)
        
        # Nome
        layout.addWidget(QLabel("Nome:"))
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Digite o nome do filme ou série")
        layout.addWidget(self.name_input)
        
        # Capa
        cover_layout = QHBoxLayout()
        self.cover_path = None
        self.cover_label = QLabel("Capa não selecionada")
        self.cover_label.setStyleSheet("border: 2px dashed #555; padding: 10px; min-height: 100px;")
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_cover = QPushButton("Escolher Capa")
        btn_cover.clicked.connect(self._choose_cover)
        cover_layout.addWidget(self.cover_label, 1)
        cover_layout.addWidget(btn_cover)
        layout.addLayout(cover_layout)
        
        # Para filmes: vídeo e legendas
        self.movie_widget = QWidget()
        movie_layout = QVBoxLayout(self.movie_widget)
        self.movie_video_path = None
        btn_movie_video = QPushButton("Escolher Vídeo")
        btn_movie_video.clicked.connect(lambda: self._choose_file("video", "movie"))
        movie_layout.addWidget(QLabel("Vídeo:"))
        movie_layout.addWidget(btn_movie_video)
        self.movie_video_label = QLabel("Nenhum vídeo selecionado")
        movie_layout.addWidget(self.movie_video_label)
        btn_movie_sub_en = QPushButton("Legenda Inglês")
        btn_movie_sub_en.clicked.connect(lambda: self._choose_file("sub_en", "movie"))
        movie_layout.addWidget(btn_movie_sub_en)
        self.movie_sub_en_label = QLabel("Nenhuma legenda EN selecionada")
        movie_layout.addWidget(self.movie_sub_en_label)
        btn_movie_sub_pt = QPushButton("Legenda Português")
        btn_movie_sub_pt.clicked.connect(lambda: self._choose_file("sub_pt", "movie"))
        movie_layout.addWidget(btn_movie_sub_pt)
        self.movie_sub_pt_label = QLabel("Nenhuma legenda PT selecionada")
        movie_layout.addWidget(self.movie_sub_pt_label)
        layout.addWidget(self.movie_widget)
        
        # Para séries: temporadas
        self.series_widget = QWidget()
        series_layout = QVBoxLayout(self.series_widget)
        self.seasons_layout = QVBoxLayout()
        series_layout.addWidget(QLabel("Temporadas:"))
        series_layout.addLayout(self.seasons_layout)
        btn_add_season = QPushButton("Adicionar Temporada")
        btn_add_season.clicked.connect(self._add_season)
        series_layout.addWidget(btn_add_season)
        self.seasons_data = []
        self.series_widget.hide()
        layout.addWidget(self.series_widget)
        
        # Botões
        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton("Salvar")
        self.btn_save.clicked.connect(self._save)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)
    
    def _on_type_changed(self, text):
        if text == "Filme":
            self.movie_widget.show()
            self.series_widget.hide()
        else:
            self.movie_widget.hide()
            self.series_widget.show()
    
    def _choose_cover(self):
        filepath, _ = QFileDialog.getOpenFileName(self, "Escolher Capa", "", "Imagens (*.jpg *.jpeg *.png *.bmp)")
        if filepath:
            self.cover_path = filepath
            pixmap = QPixmap(filepath)
            if not pixmap.isNull():
                scaled = pixmap.scaled(200, 300, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self.cover_label.setPixmap(scaled)
                self.cover_label.setText("")
    
    def _choose_file(self, file_type, media_type):
        if file_type == "video":
            filepath, _ = QFileDialog.getOpenFileName(self, "Escolher Vídeo", "", "Vídeos (*.mp4 *.mkv *.avi)")
            if filepath:
                self.movie_video_path = filepath
                self.movie_video_label.setText(os.path.basename(filepath))
        elif file_type == "sub_en":
            filepath, _ = QFileDialog.getOpenFileName(self, "Escolher Legenda Inglês", "", "Legendas (*.srt)")
            if filepath:
                if not hasattr(self, 'movie_sub_en_path'): self.movie_sub_en_path = None
                self.movie_sub_en_path = filepath
                self.movie_sub_en_label.setText(os.path.basename(filepath))
        elif file_type == "sub_pt":
            filepath, _ = QFileDialog.getOpenFileName(self, "Escolher Legenda Português", "", "Legendas (*.srt)")
            if filepath:
                if not hasattr(self, 'movie_sub_pt_path'): self.movie_sub_pt_path = None
                self.movie_sub_pt_path = filepath
                self.movie_sub_pt_label.setText(os.path.basename(filepath))
    
    def _add_season(self):
        num_seasons, ok = QInputDialog.getInt(self, "Número de Temporadas", "Quantas temporadas tem esta série?", 1, 1, 50)
        if not ok: return
        self.seasons_data = []
        # Limpar layout anterior
        while self.seasons_layout.count():
            item = self.seasons_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        # Adicionar seleção de diretório para cada temporada
        for i in range(1, num_seasons + 1):
            season_widget = QWidget()
            season_layout = QHBoxLayout(season_widget)
            season_layout.addWidget(QLabel(f"Temporada {i}:"))
            season_dir_label = QLabel("Nenhum diretório selecionado")
            season_dir_label.setStyleSheet("border: 1px solid #555; padding: 5px;")
            btn_choose_dir = QPushButton("Escolher Diretório")
            season_data = {'number': i, 'path': None, 'label': season_dir_label}
            btn_choose_dir.clicked.connect(lambda checked, data=season_data: self._choose_season_directory(data))
            season_layout.addWidget(season_dir_label, 1)
            season_layout.addWidget(btn_choose_dir)
            self.seasons_layout.addWidget(season_widget)
            self.seasons_data.append(season_data)
    
    def _choose_season_directory(self, season_data):
        dirpath = QFileDialog.getExistingDirectory(self, f"Escolher Diretório da Temporada {season_data['number']}")
        if dirpath:
            season_data['path'] = dirpath
            season_data['label'].setText(os.path.basename(dirpath))
    
    def _save(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Aviso", "Por favor, digite o nome do filme ou série.")
            return
        
        media_type = "movie" if self.type_combo.currentText() == "Filme" else "series"
        # Mapear categoria (MELHORIA 3)
        category_map = {"Filme": "movie", "Série": "series", "Desenho": "cartoon", "Anime": "anime"}
        category = category_map.get(self.category_combo.currentText(), "movie")
        
        if media_type == "movie":
            if not self.movie_video_path:
                QMessageBox.warning(self, "Aviso", "Por favor, escolha o arquivo de vídeo.")
                return
            media_id = self.db_manager.add_media_item(
                name, media_type, self.cover_path, self.movie_video_path,
                getattr(self, 'movie_sub_en_path', None), getattr(self, 'movie_sub_pt_path', None), category
            )
            QMessageBox.information(self, "Sucesso", f"Filme '{name}' adicionado com sucesso!")
        else:
            if not self.seasons_data or not any(s['path'] for s in self.seasons_data):
                QMessageBox.warning(self, "Aviso", "Por favor, adicione pelo menos uma temporada com diretório.")
                return
            media_id = self.db_manager.add_media_item(name, media_type, self.cover_path, category=category)
            # Processar temporadas e episódios
            for season_data in self.seasons_data:
                if not season_data['path']: continue
                season_id = self.db_manager.add_series_season(media_id, season_data['number'], season_data['path'])
                # Procurar arquivos de vídeo no diretório da temporada
                video_extensions = ['.mp4', '.mkv', '.avi', '.mov', '.wmv']
                video_files = []
                for root, dirs, files in os.walk(season_data['path']):
                    for file in files:
                        if any(file.lower().endswith(ext) for ext in video_extensions):
                            video_files.append(os.path.join(root, file))
                video_files.sort()
                # Adicionar episódios
                for ep_num, video_path in enumerate(video_files, 1):
                    # Procurar legendas correspondentes
                    base_name = os.path.splitext(video_path)[0]
                    sub_en = base_name + ".en.srt" if os.path.exists(base_name + ".en.srt") else None
                    if not sub_en:
                        sub_en = base_name + ".srt" if os.path.exists(base_name + ".srt") else None
                    sub_pt = base_name + ".pt.srt" if os.path.exists(base_name + ".pt.srt") else None
                    if not sub_pt:
                        sub_pt = base_name + ".pt-BR.srt" if os.path.exists(base_name + ".pt-BR.srt") else None
                    self.db_manager.add_series_episode(season_id, ep_num, video_path, sub_en, sub_pt)
            QMessageBox.information(self, "Sucesso", f"Série '{name}' adicionada com sucesso!")
        self.accept()
        return media_id

# ==============================================================================
# 3.6. DIÁLOGO PARA ESCOLHER TEMPORADA/EPISÓDIO
# ==============================================================================
class SeriesSelectionDialog(QDialog):
    def __init__(self, db_manager, media_id, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.media_id = media_id
        self.selected_episode = None
        self.setWindowTitle("Escolher Temporada e Episódio")
        self.setMinimumSize(500, 400)
        layout = QVBoxLayout(self)
        
        media_data = self.db_manager.get_media_item(media_id)
        if not media_data:
            QMessageBox.critical(self, "Erro", "Série não encontrada.")
            self.reject()
            return
        
        layout.addWidget(QLabel(f"<h2>{media_data[1]}</h2>"))
        
        # Seleção de temporada
        layout.addWidget(QLabel("Temporada:"))
        self.season_combo = QComboBox()
        seasons = self.db_manager.get_series_seasons(media_id)
        for season in seasons:
            self.season_combo.addItem(f"Temporada {season[1]}", season[0])
        self.season_combo.currentIndexChanged.connect(self._on_season_changed)
        layout.addWidget(self.season_combo)
        
        # Seleção de episódio
        layout.addWidget(QLabel("Episódio:"))
        self.episode_list = QListWidget()
        layout.addWidget(self.episode_list)
        
        # Botões
        btn_layout = QHBoxLayout()
        btn_play = QPushButton("Assistir")
        btn_play.clicked.connect(self._play_selected)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_play)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)
        
        if seasons:
            self._on_season_changed(0)
    
    def _on_season_changed(self, index):
        self.episode_list.clear()
        season_id = self.season_combo.currentData()
        if not season_id: return
        episodes = self.db_manager.get_series_episodes(season_id)
        for ep in episodes:
            ep_num, video_path, last_pos = ep[1], ep[2], ep[5]
            item_text = f"Episódio {ep_num}"
            if last_pos and last_pos > 0:
                minutes = last_pos // 60000
                item_text += f" (Continuar de {minutes}min)"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, ep[0])
            self.episode_list.addItem(item)
        if self.episode_list.count() > 0:
            self.episode_list.setCurrentRow(0)
    
    def _play_selected(self):
        current_item = self.episode_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Aviso", "Por favor, selecione um episódio.")
            return
        self.selected_episode = current_item.data(Qt.ItemDataRole.UserRole)
        self.accept()

# ==============================================================================
# 3.7. MENU ESTILO NETFLIX
# ==============================================================================
class NetflixMenuWidget(QWidget):
    def __init__(self, db_manager, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.parent_window = parent
        
        # Background com gradiente profissional
        self.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                    stop:0 #0a0a0a, stop:1 #141414);
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(25)
        
        # Header minimalista e elegante
        header_container = QWidget()
        header_container.setObjectName("MenuHeader")
        header_container.setStyleSheet("""
            QWidget#MenuHeader {
                background-color: rgba(10, 10, 10, 0.85);
                border: 1px solid rgba(255,255,255,0.04);
                border-radius: 12px;
                padding: 14px 18px;
            }
            QLabel#MenuTitle {
                font-size: 28px;
                font-weight: 800;
                color: white;
            }
            QLabel#MenuSubtitle {
                color: rgba(255,255,255,0.65);
                font-weight: 400;
                font-size: 13px;
            }
            QLabel#MenuHighlight {
                color: rgba(229, 9, 20, 0.85);
                font-weight: 600;
                font-size: 12px;
                letter-spacing: 0.1em;
            }
        """)
        header_layout = QVBoxLayout(header_container)
        header_layout.setContentsMargins(5, 0, 5, 0)
        header_layout.setSpacing(4)
        
        title_row = QHBoxLayout()
        title_label = QLabel("Cineglot Pro")
        title_label.setObjectName("MenuTitle")
        title_row.addWidget(title_label)
        self.total_media_label = QLabel("0 títulos")
        self.total_media_label.setStyleSheet("color: rgba(255,255,255,0.6); font-size: 12px; font-weight: 500;")
        title_row.addStretch()
        title_row.addWidget(self.total_media_label)
        header_layout.addLayout(title_row)
        
        subtitle_row = QHBoxLayout()
        subtitle_label = QLabel("Transforme filmes e séries em estudo guiado")
        subtitle_label.setObjectName("MenuSubtitle")
        highlight_label = QLabel("BIBLIOTECA INTELIGENTE")
        highlight_label.setObjectName("MenuHighlight")
        subtitle_row.addWidget(subtitle_label)
        subtitle_row.addStretch()
        subtitle_row.addWidget(highlight_label)
        header_layout.addLayout(subtitle_row)
        
        # Barra de busca premium com ícone
        search_container = QHBoxLayout()
        search_container.setSpacing(10)
        search_wrapper = QWidget()
        search_wrapper.setStyleSheet("""
            QWidget {
                background-color: rgba(255, 255, 255, 0.15);
                border-radius: 25px;
                padding: 5px;
            }
        """)
        search_layout = QHBoxLayout(search_wrapper)
        search_layout.setContentsMargins(15, 5, 15, 5)
        
        search_icon = QLabel("🔍")
        search_icon.setStyleSheet("font-size: 18px; background: transparent; padding: 0px;")
        search_layout.addWidget(search_icon)
        
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Buscar filmes, séries, desenhos ou animes...")
        self.search_input.setStyleSheet("""
            QLineEdit {
                background: transparent;
                color: white;
                border: none;
                font-size: 15px;
                padding: 5px;
            }
            QLineEdit::placeholder {
                color: rgba(255, 255, 255, 0.6);
            }
        """)
        self.search_input.textChanged.connect(self._filter_media)
        search_layout.addWidget(self.search_input)
        search_container.addWidget(search_wrapper)
        search_container.addStretch()
        header_layout.addLayout(search_container)
        
        layout.addWidget(header_container)
        
        # Botão de adicionar com design premium
        btn_add = QPushButton("✨ Adicionar Novo Conteúdo")
        btn_add.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #e50914, stop:1 #ff1a2a);
                color: white;
                padding: 14px 28px;
                font-size: 16px;
                font-weight: bold;
                border-radius: 8px;
                border: none;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #ff1a2a, stop:1 #ff3344);
                transform: scale(1.02);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #b20710, stop:1 #cc0a14);
            }
        """)
        btn_add.clicked.connect(self._add_media)
        layout.addWidget(btn_add)
        
        # Filtros de categoria com design moderno
        category_container = QWidget()
        category_container.setStyleSheet("background: transparent;")
        category_layout = QHBoxLayout(category_container)
        category_layout.setSpacing(12)
        
        filter_label = QLabel("Filtrar:")
        filter_label.setStyleSheet("color: rgba(255, 255, 255, 0.8); font-size: 14px; font-weight: 600;")
        category_layout.addWidget(filter_label)
        
        self.category_buttons = {}
        categories = [
            ('all', '🌐 Todos', True),
            ('movie', '🎬 Filmes', False),
            ('series', '📺 Séries', False),
            ('cartoon', '🎨 Desenhos', False),
            ('anime', '⚔️ Animes', False)
        ]
        for cat_id, cat_name, is_default in categories:
            btn = QPushButton(cat_name)
            btn.setCheckable(True)
            btn.setChecked(is_default)
            btn.clicked.connect(lambda checked, cid=cat_id: self._filter_by_category(cid))
            btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(255, 255, 255, 0.1);
                    color: rgba(255, 255, 255, 0.9);
                    padding: 10px 20px;
                    border-radius: 20px;
                    border: 2px solid transparent;
                    font-size: 13px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background-color: rgba(255, 255, 255, 0.2);
                    border: 2px solid rgba(255, 255, 255, 0.3);
                    transform: translateY(-2px);
                }
                QPushButton:checked {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #e50914, stop:1 #ff1a2a);
                    color: white;
                    border: 2px solid #ff3344;
                    font-weight: 700;
                }
            """)
            self.category_buttons[cat_id] = btn
            category_layout.addWidget(btn)
        category_layout.addStretch()
        layout.addWidget(category_container)
        
        # Scroll area com estilo moderno
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
            QScrollBar:vertical {
                background: rgba(255, 255, 255, 0.1);
                width: 10px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background: rgba(229, 9, 20, 0.6);
                border-radius: 5px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(229, 9, 20, 0.8);
            }
        """)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setSpacing(25)
        scroll_layout.setContentsMargins(10, 10, 10, 10)
        
        self.media_grid = QGridLayout()
        self.media_grid.setSpacing(20)
        scroll_layout.addLayout(self.media_grid)
        scroll_layout.addStretch()
        
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        self.card_animations = []
        self._refresh_media()
    
    def _refresh_media(self, filter_text="", category_filter=None):
        # Limpar grid
        while self.media_grid.count():
            item = self.media_grid.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.card_animations = []
        
        media_items = self.db_manager.get_all_media_items()
        # Filtrar por texto de busca (MELHORIA 1)
        if filter_text:
            filter_lower = filter_text.lower()
            media_items = [m for m in media_items if filter_lower in m[1].lower()]
        # Filtrar por categoria (MELHORIA 3)
        if category_filter and category_filter != 'all':
            filtered = []
            for m in media_items:
                if len(m) >= 8:
                    cat = m[3] if m[3] else 'movie'
                else:
                    cat = 'movie'
                if category_filter == 'series' and m[2] == 'series':
                    filtered.append(m)
                elif category_filter == cat:
                    filtered.append(m)
            media_items = filtered
        
        if hasattr(self, 'total_media_label'):
            total_filtered = len(media_items)
            self.total_media_label.setText(f"{total_filtered} título{'s' if total_filtered != 1 else ''}")
        if not media_items:
            no_media_widget = QWidget()
            no_media_widget.setStyleSheet("background: transparent;")
            no_media_layout = QVBoxLayout(no_media_widget)
            no_media_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            
            icon_label = QLabel("🎬")
            icon_label.setStyleSheet("font-size: 80px; background: transparent; padding: 20px;")
            icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            no_media_layout.addWidget(icon_label)
            
            no_media_label = QLabel("Sua biblioteca está vazia")
            no_media_label.setStyleSheet("""
                QLabel {
                    color: rgba(255, 255, 255, 0.6);
                    font-size: 24px;
                    font-weight: 600;
                    background: transparent;
                    padding: 10px;
                }
            """)
            no_media_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            no_media_layout.addWidget(no_media_label)
            
            hint_label = QLabel("Clique em 'Adicionar Novo Conteúdo' para começar sua jornada de aprendizado!")
            hint_label.setStyleSheet("""
                QLabel {
                    color: rgba(255, 255, 255, 0.4);
                    font-size: 14px;
                    background: transparent;
                    padding: 5px;
                }
            """)
            hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint_label.setWordWrap(True)
            no_media_layout.addWidget(hint_label)
            
            self.media_grid.addWidget(no_media_widget, 0, 0, 1, 4)
            return
        
        row, col = 0, 0
        max_cols = 4
        
        for media in media_items:
            # Ajustar para incluir category (MELHORIA 3)
            if len(media) >= 8:
                media_id, name, media_type, category, cover_path, video_path, last_pos, last_watched = media
            else:
                # Compatibilidade com dados antigos
                media_id, name, media_type, cover_path, video_path, last_pos, last_watched = media
                category = 'movie'  # Default
            
            # Widget do card com design premium e efeitos hover
            card = QWidget()
            card.setFixedSize(300, 460)
            card.setStyleSheet("""
                QWidget {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 rgba(42, 42, 42, 0.95), stop:1 rgba(26, 26, 26, 0.95));
                    border-radius: 12px;
                    border: 2px solid rgba(255, 255, 255, 0.1);
                }
                QWidget:hover {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 rgba(52, 52, 52, 1), stop:1 rgba(36, 36, 36, 1));
                    border: 2px solid rgba(229, 9, 20, 0.6);
                    transform: translateY(-5px);
                }
            """)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 12, 12, 12)
            card_layout.setSpacing(10)
            
            # Capa com overlay de progresso e efeito de brilho
            cover_container = QWidget()
            cover_container.setFixedSize(276, 380)
            cover_container.setStyleSheet("""
                QWidget {
                    background: transparent;
                    border-radius: 8px;
                }
            """)
            cover_layout = QVBoxLayout(cover_container)
            cover_layout.setContentsMargins(0, 0, 0, 0)
            cover_layout.setSpacing(0)
            
            cover_label = QLabel()
            cover_label.setFixedSize(276, 380)
            cover_label.setStyleSheet("""
                QLabel {
                    background-color: #1a1a1a;
                    border-radius: 8px;
                    border: 1px solid rgba(255, 255, 255, 0.1);
                }
            """)
            cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cover_label.setScaledContents(False)
            
            if cover_path and os.path.exists(cover_path):
                pixmap = QPixmap(cover_path)
                if not pixmap.isNull():
                    scaled = pixmap.scaled(276, 380, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    cover_label.setPixmap(scaled)
            else:
                cover_label.setText("📽️" if media_type == "movie" else "📺")
                cover_label.setStyleSheet("""
                    QLabel {
                        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                            stop:0 #2a2a2a, stop:1 #1a1a1a);
                        border-radius: 8px;
                        font-size: 70px;
                        color: rgba(255, 255, 255, 0.3);
                        border: 1px solid rgba(255, 255, 255, 0.1);
                    }
                """)
            
            # Barra de progresso visual melhorada
            if video_path:
                project_name = os.path.splitext(os.path.basename(video_path))[0]
            else:
                project_name = name
            progress_info = self._get_media_progress(media_id, project_name)
            
            progress_container = QWidget()
            progress_container.setFixedHeight(6)
            progress_container.setStyleSheet("background: transparent;")
            progress_layout = QVBoxLayout(progress_container)
            progress_layout.setContentsMargins(0, 0, 0, 0)
            
            if progress_info['has_progress']:
                progress_bar = QProgressBar()
                progress_bar.setFixedHeight(4)
                progress_bar.setValue(progress_info['percentage'])
                progress_bar.setStyleSheet("""
                    QProgressBar {
                        border: none;
                        background-color: rgba(0, 0, 0, 0.4);
                        border-radius: 2px;
                    }
                    QProgressBar::chunk {
                        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0 #e50914, stop:1 #ff1a2a);
                        border-radius: 2px;
                    }
                """)
                progress_bar.setTextVisible(False)
                progress_layout.addWidget(progress_bar)
            else:
                progress_layout.addWidget(QLabel())
            
            cover_layout.addWidget(progress_container)
            cover_layout.addWidget(cover_label, 1)
            card_layout.addWidget(cover_container)
            
            # Nome com estilo premium
            name_label = QLabel(name)
            name_label.setStyleSheet("""
                QLabel {
                    color: white;
                    font-size: 15px;
                    font-weight: 700;
                    background: transparent;
                    padding: 5px;
                }
            """)
            name_label.setWordWrap(True)
            name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            
            # Indicador de continuação e estatísticas melhorados
            info_layout = QVBoxLayout()
            info_layout.setSpacing(5)
            
            if last_pos and last_pos > 0:
                continue_label = QLabel("▶ Continuar Assistindo")
                continue_label.setStyleSheet("""
                    QLabel {
                        color: #e50914;
                        font-size: 12px;
                        font-weight: 600;
                        background: transparent;
                    }
                """)
                continue_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                info_layout.addWidget(continue_label)
            
            if progress_info['has_progress']:
                stats_label = QLabel(f"📊 {progress_info['mastered']}/{progress_info['total']} legendas dominadas")
                stats_label.setStyleSheet("""
                    QLabel {
                        color: rgba(255, 255, 255, 0.7);
                        font-size: 11px;
                        background: transparent;
                    }
                """)
                stats_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                info_layout.addWidget(stats_label)
            
            card_layout.addLayout(info_layout)
            card_layout.addWidget(name_label)
            
            # Botão visível de edição
            btn_edit = QPushButton("Editar ✏️")
            btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_edit.setFixedHeight(28)
            btn_edit.setStyleSheet("""
                QPushButton {
                    background-color: rgba(229, 9, 20, 0.85);
                    color: white;
                    border: none;
                    border-radius: 6px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background-color: rgba(255, 26, 42, 0.95);
                }
            """)
            btn_edit.clicked.connect(lambda checked=False, mid=media_id, mname=name, mtype=media_type, mcat=category: self._edit_media(mid, mname, mtype, mcat))
            btn_layout = QHBoxLayout()
            btn_layout.addStretch()
            btn_layout.addWidget(btn_edit)
            card_layout.addLayout(btn_layout)
            
            # Menu de contexto para deletar e editar (MELHORIA 4)
            card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            def make_context_menu(mid, mname, mtype, mcat):
                return lambda pos: self._show_card_context_menu(pos, mid, mname, mtype, mcat)
            card.customContextMenuRequested.connect(make_context_menu(media_id, name, media_type, category))
            
            # Tornar todo o card clicável
            def make_click_handler(mid, mtype):
                return lambda e: self._on_media_clicked(mid, mtype)
            card.mousePressEvent = make_click_handler(media_id, media_type)
            
            card_position = row * max_cols + col
            opacity_effect = QGraphicsOpacityEffect(card)
            card.setGraphicsEffect(opacity_effect)
            opacity_effect.setOpacity(0.0)
            animation = QPropertyAnimation(opacity_effect, b"opacity", card)
            animation.setDuration(450)
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            QTimer.singleShot(card_position * 70, animation.start)
            self.card_animations.append(animation)
            self.media_grid.addWidget(card, row, col)
            col += 1
            if col >= 4:  # 4 colunas para melhor aproveitamento do espaço
                col = 0
                row += 1
    
    def _filter_media(self):
        """Filtra os cards de mídia baseado no texto de busca (MELHORIA 1)."""
        filter_text = self.search_input.text()
        self._refresh_media(filter_text)
    
    def _get_media_progress(self, media_id, project_name):
        """Obtém estatísticas de progresso do estudo (MELHORIA 5)."""
        try:
            saved_data, _, _ = self.db_manager.load_study_progress(project_name)
            if saved_data and isinstance(saved_data, list):
                total_mastered = 0
                total_subs = 0
                for session_info in saved_data:
                    if isinstance(session_info, list) and len(session_info) >= 2:
                        chunk_indices = session_info[0]
                        mastered_list = session_info[1] if isinstance(session_info[1], list) else []
                        total_subs += len(chunk_indices)
                        total_mastered += len(mastered_list)
                if total_subs > 0:
                    percentage = int((total_mastered / total_subs) * 100)
                    return {
                        'has_progress': True,
                        'total': total_subs,
                        'mastered': total_mastered,
                        'percentage': percentage
                    }
        except Exception as e:
            print(f"Erro ao obter progresso: {e}")
        return {'has_progress': False, 'total': 0, 'mastered': 0, 'percentage': 0}
    
    def _show_card_context_menu(self, pos, media_id, media_name, media_type, category):
        """Mostra menu de contexto com opções de editar e deletar (MELHORIA 4)."""
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: rgba(30, 30, 30, 0.98);
                border: 1px solid rgba(255, 255, 255, 0.2);
                border-radius: 8px;
                padding: 5px;
            }
            QMenu::item {
                background-color: transparent;
                color: white;
                padding: 10px 20px;
                border-radius: 5px;
                font-size: 14px;
            }
            QMenu::item:selected {
                background-color: rgba(229, 9, 20, 0.8);
                color: white;
            }
            QMenu::separator {
                height: 1px;
                background: rgba(255, 255, 255, 0.1);
                margin: 5px 0px;
            }
        """)
        edit_action = QAction(f"✏️ Editar '{media_name}'", self)
        edit_action.triggered.connect(lambda: self._edit_media(media_id, media_name, media_type, category))
        delete_action = QAction(f"🗑️ Deletar '{media_name}'", self)
        delete_action.triggered.connect(lambda: self._delete_media(media_id, media_name))
        menu.addAction(edit_action)
        menu.addSeparator()
        menu.addAction(delete_action)
        menu.exec(self.mapToGlobal(pos))
    
    def _filter_by_category(self, category_id):
        """Filtra mídia por categoria (MELHORIA 3)."""
        # Desmarcar outros botões
        for cid, btn in self.category_buttons.items():
            if cid != category_id:
                btn.setChecked(False)
        # Filtrar
        filter_text = self.search_input.text()
        self._refresh_media(filter_text, category_id)
    
    def _edit_media(self, media_id, media_name, media_type, category):
        """Abre diálogo para editar filme/série (MELHORIA 4)."""
        media_data = self.db_manager.get_media_item(media_id)
        if not media_data:
            QMessageBox.warning(self, "Erro", "Item não encontrado.")
            return
        
        # Criar diálogo de edição (reutilizar AddMediaDialog)
        dialog = AddMediaDialog(self.db_manager, self)
        # media_data: id, name, type, category, cover_path, video_path, subtitle_en_path, subtitle_pt_path, last_position
        dialog.setWindowTitle(f"Editar: {media_name}")
        dialog.name_input.setText(media_name)
        if len(media_data) > 4 and media_data[4]:  # cover_path
            dialog.cover_path = media_data[4]
            if os.path.exists(media_data[4]):
                pixmap = QPixmap(media_data[4])
                if not pixmap.isNull():
                    scaled = pixmap.scaled(200, 300, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    dialog.cover_label.setPixmap(scaled)
                    dialog.cover_label.setText("")
        
        # Definir categoria
        cat_map = {"movie": 0, "series": 1, "cartoon": 2, "anime": 3}
        if len(media_data) > 3 and media_data[3]:
            cat_idx = cat_map.get(media_data[3], 0)
            dialog.category_combo.setCurrentIndex(cat_idx)
        
        if media_type == "movie":
            dialog.type_combo.setCurrentIndex(0)
            # Mostrar widget de filme
            dialog.movie_widget.show()
            dialog.series_widget.hide()
            if len(media_data) > 5 and media_data[5]:  # video_path
                dialog.movie_video_path = media_data[5]
                dialog.movie_video_label.setText(os.path.basename(media_data[5]))
            if len(media_data) > 6 and media_data[6]:  # subtitle_en_path
                dialog.movie_sub_en_path = media_data[6]
                dialog.movie_sub_en_label.setText(os.path.basename(media_data[6]))
            if len(media_data) > 7 and media_data[7]:  # subtitle_pt_path
                dialog.movie_sub_pt_path = media_data[7]
                dialog.movie_sub_pt_label.setText(os.path.basename(media_data[7]))
        else:
            dialog.type_combo.setCurrentIndex(1)
            # Mostrar widget de séries
            dialog.series_widget.show()
            dialog.movie_widget.hide()
            # Carregar temporadas existentes
            existing_seasons = self.db_manager.get_series_seasons(media_id)
            # Limpar temporadas padrão do diálogo
            while dialog.seasons_layout.count():
                child = dialog.seasons_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
            dialog.seasons_data = []
            
            # Adicionar temporadas existentes
            if existing_seasons:
                for season in existing_seasons:
                    season_data = {
                        'number': season[1],
                        'path': season[2],
                        'label': None,
                        'widget': None
                    }
                    season_widget = QWidget()
                    season_layout = QHBoxLayout(season_widget)
                    season_layout.setContentsMargins(0, 0, 0, 0)
                    
                    num_label = QLabel(f"Temporada {season_data['number']}:")
                    num_label.setMinimumWidth(100)
                    season_layout.addWidget(num_label)
                    
                    path_label = QLabel(os.path.basename(season_data['path']) if season_data['path'] else "Não definido")
                    path_label.setStyleSheet("color: rgba(255,255,255,0.7);")
                    season_data['label'] = path_label
                    season_layout.addWidget(path_label, 1)
                    
                    btn_change = QPushButton("Alterar")
                    btn_change.clicked.connect(lambda checked, sd=season_data: dialog._choose_season_directory(sd))
                    season_layout.addWidget(btn_change)
                    
                    season_data['widget'] = season_widget
                    dialog.seasons_layout.addWidget(season_widget)
                    dialog.seasons_data.append(season_data)
            
            # Modificar o botão "Adicionar Temporada" para adicionar apenas uma nova
            original_add_season = dialog._add_season
            def add_single_season():
                # Encontrar o próximo número de temporada
                existing_numbers = {s['number'] for s in dialog.seasons_data}
                next_num = 1
                while next_num in existing_numbers:
                    next_num += 1
                
                season_data = {
                    'number': next_num,
                    'path': None,
                    'label': None,
                    'widget': None
                }
                season_widget = QWidget()
                season_layout = QHBoxLayout(season_widget)
                season_layout.setContentsMargins(0, 0, 0, 0)
                
                num_label = QLabel(f"Temporada {season_data['number']}:")
                num_label.setMinimumWidth(100)
                season_layout.addWidget(num_label)
                
                path_label = QLabel("Nenhum diretório selecionado")
                path_label.setStyleSheet("color: rgba(255,255,255,0.7); border: 1px solid #555; padding: 5px;")
                season_data['label'] = path_label
                season_layout.addWidget(path_label, 1)
                
                btn_choose = QPushButton("Escolher Diretório")
                btn_choose.clicked.connect(lambda checked, sd=season_data: dialog._choose_season_directory(sd))
                season_layout.addWidget(btn_choose)
                
                season_data['widget'] = season_widget
                dialog.seasons_layout.addWidget(season_widget)
                dialog.seasons_data.append(season_data)
            dialog._add_season = add_single_season
        
        # Modificar o método _save do diálogo para atualizar em vez de criar
        original_save = dialog._save
        def save_and_update():
            name = dialog.name_input.text().strip()
            if not name:
                QMessageBox.warning(dialog, "Aviso", "Por favor, digite o nome.")
                return
            category_map = {"Filme": "movie", "Série": "series", "Desenho": "cartoon", "Anime": "anime"}
            category = category_map.get(dialog.category_combo.currentText(), "movie")
            
            # Atualizar informações básicas
            self.db_manager.update_media_item(
                media_id, 
                name=name,
                cover_path=dialog.cover_path,
                video_path=dialog.movie_video_path if media_type == "movie" else None,
                subtitle_en_path=getattr(dialog, 'movie_sub_en_path', None) if media_type == "movie" else None,
                subtitle_pt_path=getattr(dialog, 'movie_sub_pt_path', None) if media_type == "movie" else None,
                category=category
            )
            
            # Para séries: processar temporadas (adicionar novas e atualizar existentes)
            if media_type == "series":
                existing_seasons = self.db_manager.get_series_seasons(media_id)
                existing_season_numbers = {s[1]: s[0] for s in existing_seasons}  # {season_number: season_id}
                
                for season_data in dialog.seasons_data:
                    if not season_data['path']:
                        continue
                    
                    season_num = season_data['number']
                    if season_num in existing_season_numbers:
                        # Atualizar temporada existente
                        season_id = existing_season_numbers[season_num]
                        self.db_manager.cursor.execute(
                            "UPDATE series_seasons SET directory_path=? WHERE id=?",
                            (season_data['path'], season_id)
                        )
                        self.db_manager.conn.commit()
                    else:
                        # Adicionar nova temporada
                        season_id = self.db_manager.add_series_season(media_id, season_num, season_data['path'])
                        # Procurar arquivos de vídeo no diretório da temporada
                        video_extensions = ['.mp4', '.mkv', '.avi', '.mov', '.wmv']
                        video_files = []
                        for root, dirs, files in os.walk(season_data['path']):
                            for file in files:
                                if any(file.lower().endswith(ext) for ext in video_extensions):
                                    video_files.append(os.path.join(root, file))
                        video_files.sort()
                        # Adicionar episódios
                        for ep_num, video_path in enumerate(video_files, 1):
                            # Procurar legendas correspondentes
                            base_name = os.path.splitext(video_path)[0]
                            sub_en = base_name + ".en.srt" if os.path.exists(base_name + ".en.srt") else None
                            if not sub_en:
                                sub_en = base_name + ".srt" if os.path.exists(base_name + ".srt") else None
                            sub_pt = base_name + ".pt.srt" if os.path.exists(base_name + ".pt.srt") else None
                            if not sub_pt:
                                sub_pt = base_name + ".pt-BR.srt" if os.path.exists(base_name + ".pt-BR.srt") else None
                            self.db_manager.add_series_episode(season_id, ep_num, video_path, sub_en, sub_pt)
            
            QMessageBox.information(dialog, "Sucesso", f"'{name}' atualizado com sucesso!")
            dialog.accept()
            self._refresh_media(self.search_input.text(), self._get_active_category())
        
        # Desconectar o método original e conectar o de atualização
        dialog.btn_save.clicked.disconnect()
        dialog.btn_save.clicked.connect(save_and_update)
        
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._refresh_media(self.search_input.text(), self._get_active_category())
    
    def _get_active_category(self):
        """Retorna a categoria ativa do filtro."""
        for cid, btn in self.category_buttons.items():
            if btn.isChecked():
                return cid
        return 'all'
    
    def _delete_media(self, media_id, media_name):
        """Deleta um filme ou série com confirmação (MELHORIA 3)."""
        reply = QMessageBox.question(
            self, 
            "Confirmar Exclusão", 
            f"Tem certeza que deseja deletar '{media_name}'?\n\nEsta ação não pode ser desfeita e todos os dados relacionados serão perdidos.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.db_manager.delete_media_item(media_id)
                self._refresh_media(self.search_input.text())
                QMessageBox.information(self, "Sucesso", f"'{media_name}' foi deletado com sucesso.")
            except Exception as e:
                QMessageBox.critical(self, "Erro", f"Erro ao deletar: {e}")
    
    def _add_media(self):
        dialog = AddMediaDialog(self.db_manager, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._refresh_media(self.search_input.text())
    
    def _on_media_clicked(self, media_id, media_type):
        media_data = self.db_manager.get_media_item(media_id)
        if media_type == "movie":
            # media_data: id, name, type, category, cover_path, video_path, subtitle_en_path, subtitle_pt_path, last_position
            if media_data and len(media_data) > 5 and media_data[5]:  # video_path
                last_pos = media_data[8] if len(media_data) > 8 else 0
                media_name = media_data[1] if len(media_data) > 1 else os.path.splitext(os.path.basename(media_data[5]))[0]
                self.parent_window._load_media_from_library(
                    media_id, media_data[5], media_data[6], media_data[7], last_pos, display_title=media_name
                )
        else:  # series
            series_name = media_data[1] if media_data and len(media_data) > 1 else "Série"
            dialog = SeriesSelectionDialog(self.db_manager, media_id, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                episode_id = dialog.selected_episode
                # Buscar dados do episódio
                seasons = self.db_manager.get_series_seasons(media_id)
                for season in seasons:
                    episodes = self.db_manager.get_series_episodes(season[0])
                    for ep in episodes:
                        if ep[0] == episode_id:
                            # ep: id, episode_number, video_path, subtitle_en_path, subtitle_pt_path, last_position
                            last_pos = ep[5] if len(ep) > 5 else 0
                            try:
                                last_pos = int(last_pos) if last_pos else 0
                            except (ValueError, TypeError):
                                last_pos = 0
                            self.parent_window._load_media_from_library(
                                media_id, ep[2], ep[3], ep[4], last_pos, episode_id=episode_id,
                                display_title=f"{series_name} • Episódio {ep[1]}", status_message=f"Episódio {ep[1]} selecionado"
                            )
                            return

# ==============================================================================
# 4. APLICAÇÃO PRINCIPAL (CINEGLOT PRO)
# ==============================================================================
class CineglotPro(QMainWindow):
    """A janela principal do aplicativo, integrando todas as funcionalidades."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setWindowTitle("Cineglot Pro"); self.setGeometry(50, 50, 1600, 900)
        # Estilo moderno e profissional (MELHORIA 4 e 5)
        self.setStyleSheet("""
            QMainWindow { 
                background-color: #1a1a1a; 
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1a1a1a, stop:1 #0d0d0d);
            }
            QLabel, QGroupBox { 
                color: #ecf0f1; 
                font-weight: bold; 
            }
            QPushButton { 
                background-color: #2d2d2d; 
                color: white; 
                border-radius: 6px; 
                padding: 10px 15px; 
                font-weight: bold; 
                border: 1px solid #404040;
            }
            QPushButton:hover { 
                background-color: #3d3d3d; 
                border: 1px solid #555;
            }
            QPushButton:pressed {
                background-color: #1d1d1d;
            }
            QPushButton:checked { 
                background-color: #e50914; 
                border: 1px solid #ff1a2a;
            }
            QSlider::groove:horizontal { 
                border: 1px solid #404040; 
                background: #2d2d2d; 
                height: 6px; 
                border-radius: 3px; 
            }
            QSlider::handle:horizontal { 
                background: #e50914; 
                border: 2px solid #ff1a2a; 
                width: 16px; 
                margin: -6px 0; 
                border-radius: 8px; 
            }
            QSlider::handle:horizontal:hover {
                background: #ff1a2a;
                width: 18px;
            }
            QListWidget, QTextEdit { 
                background-color: #252525; 
                color: white; 
                border: 1px solid #404040;
                border-radius: 5px;
                padding: 5px;
            }
            QListWidget::item {
                padding: 8px;
                border-radius: 3px;
            }
            QListWidget::item:hover {
                background-color: #3d3d3d;
            }
            /* Removido QListWidget::item:selected para permitir cores programáticas no subtitle_mural */
            /* A regra :selected será aplicada apenas onde necessário via stylesheet específico */
            QDialog { 
                background-color: #1a1a1a; 
            }
            QStatusBar { 
                color: white; 
                font-weight: bold; 
                background-color: #252525;
            }
            QLineEdit {
                background-color: #2d2d2d;
                color: white;
                border: 1px solid #404040;
                border-radius: 5px;
                padding: 5px;
            }
            QLineEdit:focus {
                border: 2px solid #e50914;
            }
            QProgressBar {
                border: 1px solid #404040;
                border-radius: 3px;
                background-color: #2d2d2d;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #e50914;
                border-radius: 2px;
            }
        """)
        self.db_manager = DatabaseManager(); self.vlc_instance = vlc.Instance("--no-xlib")
        self.media_player = self.vlc_instance.media_player_new(); self.tts_engine = pyttsx3.init()
        # Aplicar voz TTS salva (CONFIGURAÇÕES)
        try:
            saved_voice = self.db_manager.load_setting('tts_voice', '')
            if saved_voice:
                voices = self.tts_engine.getProperty('voices')
                for voice in voices:
                    voice_name = voice.name if hasattr(voice, 'name') else str(voice)
                    if saved_voice in voice_name:
                        self.tts_engine.setProperty('voice', voice.id)
                        break
        except:
            pass
        self.project_name, self.subtitles_en, self.subtitles_pt = None, None, None; self.word_colors = {}
        self.current_media_category_label = ""
        self.current_subtitle_en_available = False
        self.current_subtitle_pt_available = False
        self.is_en_on_top = True; self.preferred_audio_lang = self.db_manager.load_setting('preferred_audio_lang', 'english')
        self.loop_mode_active = False; self.session_in_progress = False
        self.timer = QTimer(self); self.timer.setInterval(100); self.timer.timeout.connect(self._update_ui)
        # Lock para serializar chamadas TTS
        self.tts_lock = threading.Lock()
        self.all_session_subs = []; self.current_session_index = -1; self.session_goal = 0; self.mastered_subs_indices = set(); self.last_sync_index = -1
        self.subtitle_timing_adjustments = {}  # {subtitle_index: {'start_offset': int, 'end_offset': int}}
        self.current_subtitle_index = None  # Índice da legenda atual sendo exibida
        self.current_media_id = None; self.current_episode_id = None; self.showing_menu = True
        self.current_video_path = None  # Caminho do vídeo atual para uso no SRS
        self.last_saved_position = 0; self.last_save_time = 0
        # Timer para auto-save (MELHORIA 5)
        self.auto_save_timer = QTimer(self)
        self.auto_save_timer.setInterval(30000)  # 30 segundos
        self.auto_save_timer.timeout.connect(self._auto_save)
        # Controle de gravação de voz para prática de pronúncia
        self.is_recording_pronunciation = False
        self.pronunciation_recognition_thread = None
        self.pronunciation_stop_listening = None  # Para parar o reconhecimento contínuo
        self.recognized_text_so_far = ""  # Texto reconhecido até agora
        # Timer para pausa automática após legenda
        self.subtitle_pause_timer = None
        self._init_ui(); self.notification_label = NotificationLabel(self); self._setup_shortcuts(); self.statusBar().showMessage("Cineglot Pro pronto. Importe um vídeo para começar.", 10000)

    def _clean_word(self, word): return re.sub(r"^[^\w']+|[^\w']+$", "", word.lower())
    def _create_color_icon(self, color: QColor):
        pixmap = QPixmap(16, 16); pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap); painter.setRenderHint(QPainter.RenderHint.Antialiasing); painter.setBrush(color); painter.setPen(Qt.PenStyle.NoPen); painter.drawEllipse(0, 0, 15, 15); painter.end()
        return QIcon(pixmap)

    def _show_notification(self, message, duration=2500): self.notification_label.show_message(message, duration)

    def _init_ui(self):
        central_widget = QWidget(self); self.setCentralWidget(central_widget); main_layout = QVBoxLayout(central_widget); main_layout.setContentsMargins(0,0,0,0)
        
        # Menu Netflix (inicialmente visível)
        self.netflix_menu = NetflixMenuWidget(self.db_manager, self)
        main_layout.addWidget(self.netflix_menu)
        
        # Player (inicialmente oculto) com layout premium
        self.player_widget = QWidget()
        self.player_widget.setObjectName("PlayerArea")
        self.player_widget.setStyleSheet("""
            QWidget#PlayerArea {
                background-color: #050505;
                border-top: 1px solid rgba(255, 255, 255, 0.05);
            }
            QFrame#VideoPanel {
                background: transparent;
            }
            QFrame#VideoContainer {
                background: qradialgradient(cx:0.5, cy:0.5, radius:0.8,
                    fx:0.5, fy:0.5,
                    stop:0 rgba(255,255,255,0.05),
                    stop:1 rgba(0,0,0,0.8));
                border-radius: 18px;
                border: 1px solid rgba(255,255,255,0.08);
            }
            QFrame#RightPanel {
                background: transparent;
            }
            QWidget#ControlsCard {
                background-color: rgba(20, 20, 20, 0.9);
                border-radius: 14px;
                border: 1px solid rgba(255,255,255,0.05);
            }
            QFrame#ToolsCard {
                background-color: rgba(20, 20, 20, 0.85);
                border-radius: 14px;
                border: 1px solid rgba(255,255,255,0.05);
            }
        """)
        player_layout = QVBoxLayout(self.player_widget)
        player_layout.setContentsMargins(25, 25, 25, 25)
        player_layout.setSpacing(20)

        # Cabeçalho do player
        header_card = QFrame()
        header_card.setObjectName("PlayerHeaderCard")
        header_card.setStyleSheet("""
            QFrame#PlayerHeaderCard {
                background: rgba(0,0,0,0);
                border: none;
            }
            QLabel#HeaderTitle {
                font-size: 22px;
                font-weight: 700;
                color: white;
            }
            QLabel#HeaderBadge {
                background: rgba(229, 9, 20, 0.12);
                color: #ff4d5d;
                border-radius: 10px;
                padding: 4px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            QLabel#HeaderMeta, QLabel#HeaderStatus {
                color: rgba(255,255,255,0.75);
                font-size: 12px;
            }
        """)
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(8, 0, 8, 0)
        header_layout.setSpacing(4)
        title_row = QHBoxLayout()
        self.media_title_label = QLabel("Selecione um título para iniciar seu estudo")
        self.media_title_label.setObjectName("HeaderTitle")
        self.media_badge_label = QLabel("Studio Mode")
        self.media_badge_label.setObjectName("HeaderBadge")
        title_row.addWidget(self.media_title_label)
        title_row.addStretch()
        title_row.addWidget(self.media_badge_label)
        meta_row = QHBoxLayout()
        self.media_meta_label = QLabel("Nenhum arquivo carregado | Legendas EN/PT pendentes")
        self.media_meta_label.setObjectName("HeaderMeta")
        meta_row.addWidget(self.media_meta_label)
        meta_row.addStretch()
        status_row = QHBoxLayout()
        self.media_status_label = QLabel("Importe um vídeo para desbloquear todos os recursos de aprendizado.")
        self.media_status_label.setObjectName("HeaderStatus")
        status_row.addWidget(self.media_status_label)
        status_row.addStretch()
        header_layout.addLayout(title_row)
        header_layout.addLayout(meta_row)
        header_layout.addLayout(status_row)
        player_layout.addWidget(header_card)
        self._update_player_meta_labels()

        # Conteúdo principal do player
        content_frame = QFrame()
        content_frame.setStyleSheet("QFrame { background: transparent; }")
        content_layout = QHBoxLayout(content_frame)
        content_layout.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        left_panel = QFrame()
        left_panel.setObjectName("VideoPanel")
        left_panel_layout = QVBoxLayout(left_panel)
        left_panel_layout.setContentsMargins(0, 0, 0, 0)
        left_panel_layout.setSpacing(15)
        video_container = QFrame()
        video_container.setObjectName("VideoContainer")
        video_layout = QVBoxLayout(video_container)
        video_layout.setContentsMargins(10, 10, 10, 10)
        self.video_frame = QFrame()
        self.video_frame.setObjectName("VideoSurface")
        self.video_frame.setStyleSheet("""
            QFrame#VideoSurface {
                background-color: black;
                border-radius: 12px;
            }
        """)
        video_layout.addWidget(self.video_frame)
        left_panel_layout.addWidget(video_container, 1)
        self.media_player.set_hwnd(self.video_frame.winId())
        controls_widget = self._create_controls_layout()
        left_panel_layout.addWidget(controls_widget)
        right_panel = QFrame()
        right_panel.setObjectName("RightPanel")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(15)
        tools_card = QFrame()
        tools_card.setObjectName("ToolsCard")
        tools_layout = QHBoxLayout(tools_card); btn_back_menu = QPushButton("← Voltar ao Menu"); btn_back_menu.clicked.connect(self._show_menu); btn_import_video = QPushButton("Importar Vídeo"); btn_import_sub_en = QPushButton("Legenda EN"); btn_import_sub_pt = QPushButton("Legenda PT")
        btn_import_video.clicked.connect(self._import_video); btn_import_sub_en.clicked.connect(lambda: self._import_subtitles('en')); btn_import_sub_pt.clicked.connect(lambda: self._import_subtitles('pt'))
        for btn in [btn_back_menu, btn_import_video, btn_import_sub_en, btn_import_sub_pt]: tools_layout.addWidget(btn)
        right_layout.addWidget(tools_card)
        analysis_groupbox = QGroupBox("Análise de Legenda"); analysis_groupbox.setStyleSheet("""
            QGroupBox {
                background-color: rgba(20, 20, 20, 0.9);
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 14px;
                margin-top: 18px;
                padding: 18px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 8px;
                color: #e50914;
                font-size: 14px;
            }
        """); analysis_layout = QVBoxLayout()
        self.analysis_en = QTextEdit("Legenda em Inglês..."); self.analysis_pt = QTextEdit("Tradução em Português...")
        for editor in [self.analysis_en, self.analysis_pt]: 
            editor.setReadOnly(True); 
            editor.setFont(QFont("Arial", 12))
            editor.setMinimumHeight(60)
            editor.setMaximumHeight(80)
        self.analysis_en.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); self.analysis_en.customContextMenuRequested.connect(self._show_selection_context_menu)
        # Conectar sinais para mostrar significado da palavra selecionada
        # QTextEdit não tem selectionChanged, então usamos cursorPositionChanged e copyAvailable
        self.analysis_en.cursorPositionChanged.connect(self._on_word_selection_changed)
        self.analysis_en.copyAvailable.connect(self._on_word_selection_changed)
        # Armazenar a tradução completa da legenda atual para restaurar quando não houver seleção
        self.current_subtitle_pt_text = ""
        analysis_btn_layout = QHBoxLayout(); 
        self.btn_loop = QPushButton("Loop 🔁"); 
        btn_speak_selection = QPushButton("Ouvir 🔊"); 
        self.btn_practice_pronunciation = QPushButton("Praticar Pronúncia 🎤")
        self.btn_mastered = QPushButton("Dominada ✓")
        self.btn_loop.setCheckable(True); 
        self.btn_loop.clicked.connect(self._toggle_loop); 
        btn_speak_selection.clicked.connect(self._speak_selection); 
        self.btn_practice_pronunciation.clicked.connect(self._practice_pronunciation)
        self.btn_mastered.clicked.connect(self._master_current_subtitle)
        for btn in [btn_speak_selection, self.btn_practice_pronunciation, self.btn_loop, self.btn_mastered]: 
            analysis_btn_layout.addWidget(btn)
        
        # Botões de ajuste de timing - compactos mas legíveis
        timing_layout = QHBoxLayout()
        timing_layout.addWidget(QLabel("Timing:"))
        self.btn_start_earlier = QPushButton("Start ←")
        self.btn_start_later = QPushButton("Start →")
        self.btn_end_earlier = QPushButton("End ←")
        self.btn_end_later = QPushButton("End →")
        self.btn_start_earlier.setToolTip("Start -100ms")
        self.btn_start_later.setToolTip("Start +100ms")
        self.btn_end_earlier.setToolTip("End -100ms")
        self.btn_end_later.setToolTip("End +100ms")
        self.btn_start_earlier.clicked.connect(lambda: self._adjust_subtitle_timing('start', -100))
        self.btn_start_later.clicked.connect(lambda: self._adjust_subtitle_timing('start', 100))
        self.btn_end_earlier.clicked.connect(lambda: self._adjust_subtitle_timing('end', -100))
        self.btn_end_later.clicked.connect(lambda: self._adjust_subtitle_timing('end', 100))
        for btn in [self.btn_start_earlier, self.btn_start_later, self.btn_end_earlier, self.btn_end_later]:
            btn.setMinimumWidth(70)
            btn.setMaximumWidth(80)
            btn.setMinimumHeight(28)
            btn.setStyleSheet("font-size: 10px; padding: 2px;")
            timing_layout.addWidget(btn)
        timing_layout.addStretch()
        analysis_btn_layout.addLayout(timing_layout)
        
        # Widget para mostrar texto reconhecido em tempo real durante prática de pronúncia
        self.pronunciation_realtime_label = QLabel("")
        self.pronunciation_realtime_label.setStyleSheet("""
            QLabel {
                background-color: rgba(40, 40, 40, 0.9);
                border: 2px solid #e50914;
                border-radius: 8px;
                padding: 10px;
                color: #ffffff;
                font-size: 14px;
                min-height: 50px;
            }
        """)
        self.pronunciation_realtime_label.setWordWrap(True)
        self.pronunciation_realtime_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.pronunciation_realtime_label.setTextFormat(Qt.TextFormat.RichText)  # Permitir HTML
        self.pronunciation_realtime_label.hide()  # Oculto inicialmente
        
        # Adicionar layouts com espaçamento adequado
        analysis_layout.addWidget(self.analysis_en)
        analysis_layout.addWidget(self.analysis_pt)
        analysis_layout.addWidget(self.pronunciation_realtime_label)
        analysis_layout.addLayout(analysis_btn_layout)
        analysis_layout.setSpacing(6)
        analysis_groupbox.setLayout(analysis_layout)
        analysis_groupbox.setFixedHeight(320)
        action_card = QFrame(); action_card.setStyleSheet("background-color: rgba(20,20,20,0.9); border-radius: 14px; border: 1px solid rgba(255,255,255,0.05);"); action_layout = QHBoxLayout(action_card); btn_open_srs = QPushButton("Revisar Vocabulário"); btn_open_dict = QPushButton("Gerenciar Dicionário"); btn_view_progress = QPushButton("📅 Ver Progresso"); btn_settings = QPushButton("⚙️ Configurações")
        btn_open_srs.clicked.connect(self._open_srs_dialog); btn_open_dict.clicked.connect(self._open_dict_dialog); btn_view_progress.clicked.connect(self._show_progress_dialog); btn_settings.clicked.connect(self._open_settings_dialog)
        action_layout.addWidget(btn_open_srs); action_layout.addWidget(btn_open_dict); action_layout.addWidget(btn_view_progress); action_layout.addWidget(btn_settings)
        session_groupbox = QGroupBox("Sessão de Estudo"); session_groupbox.setStyleSheet("""
            QGroupBox {
                background-color: rgba(20, 20, 20, 0.9);
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 14px;
                margin-top: 18px;
                padding: 18px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 8px;
                color: #e50914;
                font-size: 14px;
            }
        """); session_layout = QVBoxLayout()
        session_nav_layout = QHBoxLayout(); self.btn_prev_session = QPushButton("< Anterior"); self.session_progress_label = QLabel("Sessão: 0/0 | Progresso: 0/0"); self.btn_next_session = QPushButton("Próxima >")
        self.btn_prev_session.clicked.connect(lambda: self._navigate_session(-1)); self.btn_next_session.clicked.connect(lambda: self._navigate_session(1))
        for w in [self.btn_prev_session, self.session_progress_label, self.btn_next_session]: session_nav_layout.addWidget(w)
        self.session_progress_bar = QProgressBar(); self.session_progress_bar.setValue(0); self.session_progress_bar.setTextVisible(False)
        session_layout.addLayout(session_nav_layout); session_layout.addWidget(self.session_progress_bar); session_groupbox.setLayout(session_layout)
        self.subtitle_mural = QListWidget(); self.subtitle_mural.itemClicked.connect(self._jump_to_subtitle)
        self.subtitle_mural.setFont(QFont("Arial", 12))
        # Stylesheet específico que preserva cor verde de itens dominados
        # Não usar :selected aqui para não sobrescrever setBackground()
        # Usar !important não funciona em Qt, então vamos usar um stylesheet mais específico
        self.subtitle_mural.setStyleSheet("""
            QListWidget::item { 
                padding: 8px 4px; 
            }
            QListWidget::item:hover {
                background-color: #3d3d3d;
            }
            /* Remover regra :selected para permitir cores programáticas */
        """)
        # Menu de contexto para ações rápidas
        self.subtitle_mural.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.subtitle_mural.customContextMenuRequested.connect(self._show_subtitle_context_menu)
        # Conectar sinal para reaplicar cor verde quando item é selecionado
        self.subtitle_mural.itemSelectionChanged.connect(self._preserve_mastered_colors)
        subtitle_card = QFrame(); subtitle_card.setStyleSheet("background-color: rgba(20,20,20,0.9); border-radius: 14px; border: 1px solid rgba(255,255,255,0.05);"); subtitle_layout = QVBoxLayout(subtitle_card); subtitle_label = QLabel("Mural de Legendas"); subtitle_label.setStyleSheet("color: #e50914; font-weight: 700;"); subtitle_layout.addWidget(subtitle_label); subtitle_layout.addWidget(self.subtitle_mural)
        
        for w in [analysis_groupbox, action_card, session_groupbox, subtitle_card]: right_layout.addWidget(w)
        right_layout.addStretch()
        splitter.addWidget(left_panel); splitter.addWidget(right_panel); splitter.setSizes([1100, 500])
        content_layout.addWidget(splitter)
        player_layout.addWidget(content_frame, 1)
        main_layout.addWidget(self.player_widget)
        self.player_widget.hide()
        self._setup_subtitle_labels()

    def _setup_subtitle_labels(self):
        self.lbl_subtitle_en = QLabel("", self); self.lbl_subtitle_pt = QLabel("", self)
        # Background mais sutil e menor (MELHORIA 1)
        subtitle_style = "background-color: rgba(0,0,0,100); padding: 3px 8px; border-radius: 3px; color: white;"
        for lbl in [self.lbl_subtitle_en, self.lbl_subtitle_pt]: 
            lbl.setWordWrap(True); 
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter); 
            lbl.setStyleSheet(subtitle_style)
            lbl.hide()
        self.lbl_subtitle_en.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); self.lbl_subtitle_en.customContextMenuRequested.connect(self._show_main_subtitle_context_menu)
        # Aplicar configurações salvas
        self._apply_subtitle_settings()
    
    def _apply_subtitle_settings(self):
        """Aplica as configurações de legendas salvas (CONFIGURAÇÕES)."""
        if not hasattr(self, 'lbl_subtitle_en') or not hasattr(self, 'lbl_subtitle_pt'):
            return
        # Tamanhos
        en_size = int(self.db_manager.load_setting('subtitle_en_size', 22))
        pt_size = int(self.db_manager.load_setting('subtitle_pt_size', 18))
        self.lbl_subtitle_en.setFont(QFont("Arial", en_size, QFont.Weight.Bold))
        self.lbl_subtitle_pt.setFont(QFont("Arial", pt_size))
        # Cores
        en_color = self.db_manager.load_setting('subtitle_en_color', 'white')
        pt_color = self.db_manager.load_setting('subtitle_pt_color', 'white')
        # Background (CORREÇÃO ROBUSTA)
        remove_bg = self.db_manager.load_setting('subtitle_remove_bg', 'false') == 'true'
        bg_color_str = self.db_manager.load_setting('subtitle_bg_color', 'rgba(0,0,0,100)')
        if remove_bg:
            # Usar rgba(0,0,0,0) ao invés de transparent para garantir compatibilidade
            bg_style = "background-color: rgba(0,0,0,0); padding: 3px 8px; border-radius: 3px;"
            # NÃO usar WA_TranslucentBackground pois pode esconder as legendas (CORREÇÃO)
            # self.lbl_subtitle_en.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            # self.lbl_subtitle_pt.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        else:
            bg_style = f"background-color: {bg_color_str}; padding: 3px 8px; border-radius: 3px;"
            # self.lbl_subtitle_en.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            # self.lbl_subtitle_pt.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        en_style = f"{bg_style} color: {en_color};"
        pt_style = f"{bg_style} color: {pt_color};"
        # Aplicar estilo de forma forçada (CORREÇÃO BACKGROUND)
        self.lbl_subtitle_en.setStyleSheet("")  # Limpar primeiro
        self.lbl_subtitle_pt.setStyleSheet("")  # Limpar primeiro
        # Aplicar imediatamente
        self.lbl_subtitle_en.setStyleSheet(en_style)
        self.lbl_subtitle_pt.setStyleSheet(pt_style)
        # Forçar atualização visual
        self.lbl_subtitle_en.repaint()
        self.lbl_subtitle_pt.repaint()
        # Aplicar voz TTS
        try:
            saved_voice = self.db_manager.load_setting('tts_voice', '')
            if saved_voice and hasattr(self, 'tts_engine'):
                voices = self.tts_engine.getProperty('voices')
                for voice in voices:
                    voice_name = voice.name if hasattr(voice, 'name') else str(voice)
                    if saved_voice in voice_name:
                        self.tts_engine.setProperty('voice', voice.id)
                        break
        except:
            pass
        # Atualizar posição
        self.resizeEvent(None)

    def _create_controls_layout(self):
        controls_card = QWidget()
        controls_card.setObjectName("ControlsCard")
        layout = QHBoxLayout(controls_card)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(12)
        self.btn_play_pause = QPushButton("▶ Play")
        self.btn_play_pause.setFixedWidth(110)
        self.btn_play_pause.clicked.connect(self._play_pause)
        self.btn_rewind = QPushButton("⏪ -5s")
        self.btn_rewind.setToolTip("Voltar 5 segundos")
        self.btn_rewind.clicked.connect(self._seek_backward)
        self.btn_forward = QPushButton("+5s ⏩")
        self.btn_forward.setToolTip("Avançar 5 segundos")
        self.btn_forward.clicked.connect(self._seek_forward)
        self.progress_slider = QSlider(Qt.Orientation.Horizontal)
        self.progress_slider.sliderMoved.connect(self._set_position)
        self.lbl_time = QLabel("00:00:00 / 00:00:00")
        self.lbl_time.setStyleSheet("color: #e0e0e0; font-weight: 600; min-width: 150px;")
        
        # Controle de volume (MELHORIA 3)
        volume_container = QWidget()
        volume_container.setStyleSheet("background-color: rgba(255,255,255,0.05); border-radius: 12px;")
        volume_layout = QHBoxLayout(volume_container)
        volume_layout.setContentsMargins(12, 6, 12, 6)
        volume_layout.setSpacing(8)
        volume_label = QLabel("🔊")
        volume_label.setFixedWidth(24)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setMinimum(0)
        self.volume_slider.setMaximum(150)
        # Carregar volume salvo ou usar padrão 100
        saved_volume = int(self.db_manager.load_setting('player_volume', '100'))
        self.volume_slider.setValue(saved_volume)
        self.volume_slider.setFixedWidth(120)
        self.volume_slider.valueChanged.connect(self._set_volume)
        self.volume_label_value = QLabel(f"{saved_volume}%")
        self.volume_label_value.setFixedWidth(50)
        self.volume_label_value.setStyleSheet("color: white; font-size: 12px; font-weight: 600;")
        volume_layout.addWidget(volume_label)
        volume_layout.addWidget(self.volume_slider)
        volume_layout.addWidget(self.volume_label_value)
        
        btn_swap_subs = QPushButton("Trocar Legendas")
        btn_swap_subs.setToolTip("Inverter Posição das Legendas")
        btn_swap_subs.clicked.connect(self._swap_subtitles_position)
        self.audio_menu = QMenu(self)
        btn_audio = QPushButton("Faixa de Áudio")
        btn_audio.setMenu(self.audio_menu)
        layout.addWidget(self.btn_play_pause)
        layout.addWidget(self.btn_rewind)
        layout.addWidget(self.btn_forward)
        layout.addWidget(self.progress_slider, 1)
        layout.addWidget(self.lbl_time)
        layout.addWidget(volume_container)
        layout.addWidget(btn_audio)
        layout.addWidget(btn_swap_subs)
        return controls_card

    def _update_player_meta_labels(self):
        """Atualiza o texto de metadados do player com base nas legendas disponíveis."""
        if not hasattr(self, 'media_meta_label'):
            return
        meta_parts = []
        if getattr(self, 'current_media_category_label', ""):
            meta_parts.append(self.current_media_category_label)
        meta_parts.append("Legenda EN ✅" if getattr(self, 'current_subtitle_en_available', False) else "Legenda EN —")
        meta_parts.append("Legenda PT ✅" if getattr(self, 'current_subtitle_pt_available', False) else "Legenda PT —")
        self.media_meta_label.setText(" | ".join(meta_parts))

    def _set_volume(self, value):
        """Define o volume do player (0-150%) (MELHORIA 3)."""
        try:
            # VLC aceita valores acima de 100 para amplificação
            # Valor máximo do VLC é 200, então 150% = 150
            vlc_volume = min(200, int(value * 200 / 150))  # Converter 0-150 para 0-200
            self.media_player.audio_set_volume(vlc_volume)
            self.volume_label_value.setText(f"{value}%")
            # Salvar volume no banco de dados
            self.db_manager.save_setting('player_volume', str(value))
        except Exception as e:
            print(f"Erro ao definir volume: {e}")

    def _setup_shortcuts(self):
        """Configura atalhos de teclado (MELHORIA 4)."""
        # Controles básicos
        QShortcut(QKeySequence(Qt.Key.Key_Space), self).activated.connect(self._play_pause)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self).activated.connect(self._seek_forward)
        QShortcut(QKeySequence(Qt.Key.Key_Left), self).activated.connect(self._seek_backward)
        # Navegação de legendas
        QShortcut(QKeySequence("Ctrl+Right"), self).activated.connect(lambda: self._seek_subtitle(1))
        QShortcut(QKeySequence("Ctrl+Left"), self).activated.connect(lambda: self._seek_subtitle(-1))
        # Novos atalhos (MELHORIA 4)
        QShortcut(QKeySequence("Ctrl+M"), self).activated.connect(self._toggle_loop)
        QShortcut(QKeySequence("Ctrl+Shift+M"), self).activated.connect(self._master_current_subtitle)
        QShortcut(QKeySequence("Ctrl+B"), self).activated.connect(self._show_menu)
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self._focus_search)
        QShortcut(QKeySequence("Esc"), self).activated.connect(self._handle_escape)
        QShortcut(QKeySequence("Ctrl+Up"), self).activated.connect(lambda: self._seek_subtitle(-10))
        QShortcut(QKeySequence("Ctrl+Down"), self).activated.connect(lambda: self._seek_subtitle(10))
        # Auto-save (MELHORIA 5)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self._manual_save)
    
    def _focus_search(self):
        """Foca na barra de busca do menu (MELHORIA 4)."""
        if self.showing_menu and hasattr(self.netflix_menu, 'search_input'):
            self.netflix_menu.search_input.setFocus()
    
    def _handle_escape(self):
        """Lida com a tecla Escape (MELHORIA 4)."""
        if not self.showing_menu:
            self._show_menu()
    
    def _auto_save(self):
        """Salva progresso automaticamente (MELHORIA 5)."""
        if self.project_name and not self.showing_menu:
            # Salvar posição do vídeo
            if self.current_media_id and self.media_player.get_media():
                current_pos = self.media_player.get_time()
                if self.current_episode_id:
                    self.db_manager.update_episode_last_position(self.current_episode_id, current_pos)
                else:
                    self.db_manager.update_media_last_position(self.current_media_id, current_pos)
            # Salvar progresso da sessão
            self._save_study_progress()
    
    def _manual_save(self):
        """Salva manualmente com Ctrl+S (MELHORIA 5)."""
        if self.showing_menu:
            return
        self._auto_save()
        self._show_notification("💾 Progresso salvo!", 2000)
    
    def _show_menu(self):
        """Mostra o menu com animação de fade (MELHORIA 4)."""
        # Salvar posição atual antes de voltar ao menu
        if self.current_media_id and self.media_player.get_media():
            current_pos = self.media_player.get_time()
            if self.current_episode_id:
                self.db_manager.update_episode_last_position(self.current_episode_id, current_pos)
            else:
                self.db_manager.update_media_last_position(self.current_media_id, current_pos)
        # Cancelar timer de pausa automática antes de parar o vídeo
        if self.subtitle_pause_timer is not None:
            self.subtitle_pause_timer.stop()
            self.subtitle_pause_timer = None
        self.media_player.stop()
        # Esconder legendas flutuantes ANTES de mostrar o menu (CORREÇÃO BUG)
        if hasattr(self, 'lbl_subtitle_en'):
            self.lbl_subtitle_en.hide()
        if hasattr(self, 'lbl_subtitle_pt'):
            self.lbl_subtitle_pt.hide()
        # Animação de transição
        self.player_widget.hide()
        self.netflix_menu.show()
        # Animação de fade-in para o menu
        fade_anim = QPropertyAnimation(self.netflix_menu, b"windowOpacity")
        fade_anim.setDuration(300)
        fade_anim.setStartValue(0.0)
        fade_anim.setEndValue(1.0)
        fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade_anim.start()
        self.showing_menu = True
        # Parar auto-save quando voltar ao menu (MELHORIA 5)
        if self.auto_save_timer.isActive():
            self.auto_save_timer.stop()
        self.netflix_menu._refresh_media()
    
    def _load_media_from_library(self, media_id, video_path, subtitle_en_path=None, subtitle_pt_path=None, last_position=0, episode_id=None, display_title=None, status_message=None):
        if not video_path or not os.path.exists(video_path):
            QMessageBox.warning(self, "Erro", "Arquivo de vídeo não encontrado.")
            return
        self.current_media_id = media_id
        self.current_episode_id = episode_id
        self.current_video_path = video_path  # Salvar para uso no SRS com áudio
        # Converter last_position para int (CORREÇÃO)
        try:
            last_pos_int = int(last_position) if last_position else 0
        except (ValueError, TypeError):
            last_pos_int = 0
        self.last_saved_position = last_pos_int
        self.subtitle_mural.clear(); self.analysis_en.clear(); self.analysis_pt.clear(); self.subtitles_en = self.subtitles_pt = None; self.all_session_subs = []; self.session_in_progress = False
        self.project_name = os.path.splitext(os.path.basename(video_path))[0]; self.word_colors = self.db_manager.get_word_colors_for_project(self.project_name)
        media_record = self.db_manager.get_media_item(media_id)
        if not display_title:
            if media_record and len(media_record) > 1:
                display_title = media_record[1]
            else:
                display_title = os.path.splitext(os.path.basename(video_path))[0]
        media_type = None
        if media_record and len(media_record) > 2:
            media_type = media_record[2]
        elif episode_id:
            media_type = "series"
        type_map = {"movie": "Filme", "series": "Série", "cartoon": "Desenho", "anime": "Anime"}
        self.current_media_category_label = f"Tipo: {type_map.get(media_type, 'Conteúdo')}"
        media = self.vlc_instance.media_new(video_path); self.media_player.set_media(media)
        if last_pos_int and last_pos_int > 0:
            QTimer.singleShot(500, lambda: self.media_player.set_time(last_pos_int))
        # Carregar legendas se disponíveis
        if subtitle_en_path and os.path.exists(subtitle_en_path):
            self._load_subtitle_file(subtitle_en_path, 'en')
        if subtitle_pt_path and os.path.exists(subtitle_pt_path):
            self._load_subtitle_file(subtitle_pt_path, 'pt')
        self.current_subtitle_en_available = self.subtitles_en is not None
        self.current_subtitle_pt_available = self.subtitles_pt is not None
        if hasattr(self, 'media_title_label'):
            self.media_title_label.setText(f"🎞️ {display_title}")
        base_status = f"Última posição salva: {self._ms_to_time(last_pos_int)}"
        if hasattr(self, 'media_status_label'):
            if status_message:
                self.media_status_label.setText(f"{status_message} • {base_status}")
            else:
                self.media_status_label.setText(base_status)
        self._update_player_meta_labels()
        QTimer.singleShot(1000, self._populate_audio_menu)
        # Animação de transição para o player (MELHORIA 4)
        self.netflix_menu.hide()
        self.player_widget.show()
        # Mostrar legendas APENAS quando o player estiver visível (CORREÇÃO BUG)
        if hasattr(self, 'lbl_subtitle_en'):
            self.lbl_subtitle_en.show()
        if hasattr(self, 'lbl_subtitle_pt'):
            self.lbl_subtitle_pt.show()
        fade_anim = QPropertyAnimation(self.player_widget, b"windowOpacity")
        fade_anim.setDuration(300)
        fade_anim.setStartValue(0.0)
        fade_anim.setEndValue(1.0)
        fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade_anim.start()
        self.showing_menu = False
        if not self.timer.isActive(): self.timer.start()
        # Aplicar volume salvo após carregar o vídeo
        if hasattr(self, 'volume_slider'):
            QTimer.singleShot(500, lambda: self._set_volume(self.volume_slider.value()))
        # Iniciar auto-save (MELHORIA 5)
        if not self.auto_save_timer.isActive():
            self.auto_save_timer.start()
    
    def _load_subtitle_file(self, filepath, lang):
        """Carrega arquivo de legenda com múltiplos encodings e restaura progresso se disponível."""
        if not filepath or not os.path.exists(filepath):
            QMessageBox.warning(self, "Erro", f"Arquivo de legenda não encontrado: {filepath}")
            return
        # Lista expandida de encodings comuns (CORREÇÃO ENCODING)
        encodings_to_try = [
            'utf-8', 
            'latin-1',  # ISO-8859-1, mas mais permissivo
            'windows-1252', 
            'cp1252',  # Windows-1252 alternativo
            'iso-8859-1',
            'utf-16',
            'utf-16-le',
            'utf-16-be',
            'cp1250',  # Central Europe
            'cp1251',  # Cyrillic
            'mbcs'  # Windows default (Windows only)
        ]
        loaded_subs = None
        successful_encoding = None
        for encoding in encodings_to_try:
            try: 
                loaded_subs = pysrt.open(filepath, encoding=encoding)
                successful_encoding = encoding
                break
            except (UnicodeDecodeError, UnicodeError, LookupError) as e:
                # Silenciar erros de encoding, apenas tentar próximo
                continue
            except Exception as e:
                # Outros erros podem ser ignorados também
                continue
        if loaded_subs:
            if successful_encoding:
                print(f"Legenda carregada com encoding: {successful_encoding}")
            if lang == 'en': 
                self.subtitles_en = loaded_subs
                # Carregar ajustes de timing
                self._load_subtitle_timing_adjustments()
                # Tentar carregar progresso salvo
                saved_data, saved_mastered, saved_index = self.db_manager.load_study_progress(self.project_name)
                if saved_data and isinstance(saved_data, list) and len(saved_data) > 0:
                    # Restaurar sessões salvas
                    try:
                        self.all_session_subs = []
                        for session_info in saved_data:
                            if isinstance(session_info, list) and len(session_info) >= 2:
                                # session_info é [chunk_indices, mastered_list]
                                chunk_indices = session_info[0]
                                mastered_list = session_info[1] if isinstance(session_info[1], list) else []
                                mastered_set = set(mastered_list)
                                # Reconstruir chunk de legendas a partir dos índices (0-based)
                                chunk = []
                                for idx in chunk_indices:
                                    if isinstance(idx, int) and 0 <= idx < len(self.subtitles_en):
                                        try:
                                            chunk.append(self.subtitles_en[idx])
                                        except (IndexError, AttributeError):
                                            continue
                                if chunk:
                                    self.all_session_subs.append([chunk, mastered_set])
                        if self.all_session_subs:
                            self.current_session_index = min(saved_index, len(self.all_session_subs) - 1) if saved_index >= 0 else 0
                            self.session_in_progress = True
                            self._load_session(self.current_session_index)
                            self.statusBar().showMessage(f"Progresso restaurado! {len(self.all_session_subs)} sessão(ões) carregada(s).", 5000)
                        else:
                            self.all_session_subs = []
                            self._start_new_session()
                    except (TypeError, IndexError, KeyError, AttributeError) as e:
                        print(f"Erro ao restaurar progresso: {e}")
                        self.all_session_subs = []
                        self._start_new_session()
                else:
                    self.all_session_subs = []
                    self._start_new_session()
            else: 
                self.subtitles_pt = loaded_subs
            self.statusBar().showMessage(f"Legenda {lang.upper()} carregada.", 5000)
        else:
            # Se nenhum encoding funcionou, tentar conversão (CORREÇÃO ENCODING)
            try:
                with open(filepath, 'rb') as f:
                    content = f.read()
                # Tentar decodificar com latin-1 (aceita qualquer byte) e converter para UTF-8
                for encoding in ['latin-1', 'cp1252', 'windows-1252', 'iso-8859-1']:
                    try:
                        text = content.decode(encoding)
                        # Criar arquivo temporário em UTF-8
                        temp_fd, temp_file = tempfile.mkstemp(suffix='.srt', text=True)
                        try:
                            with os.fdopen(temp_fd, 'w', encoding='utf-8') as f:
                                f.write(text)
                            loaded_subs = pysrt.open(temp_file, encoding='utf-8')
                            os.remove(temp_file)
                            if lang == 'en':
                                self.subtitles_en = loaded_subs
                            else:
                                self.subtitles_pt = loaded_subs
                            self.statusBar().showMessage(f"Legenda {lang.upper()} carregada (encoding convertido).", 5000)
                            if lang == 'en':
                                saved_data, saved_mastered, saved_index = self.db_manager.load_study_progress(self.project_name)
                                if saved_data and isinstance(saved_data, list) and len(saved_data) > 0:
                                    try:
                                        self.all_session_subs = []
                                        for session_info in saved_data:
                                            if isinstance(session_info, list) and len(session_info) >= 2:
                                                chunk_indices = session_info[0]
                                                mastered_list = session_info[1] if isinstance(session_info[1], list) else []
                                                mastered_set = set(mastered_list)
                                                chunk = []
                                                for idx in chunk_indices:
                                                    if isinstance(idx, int) and 0 <= idx < len(self.subtitles_en):
                                                        try:
                                                            chunk.append(self.subtitles_en[idx])
                                                        except (IndexError, AttributeError):
                                                            continue
                                                if chunk:
                                                    self.all_session_subs.append([chunk, mastered_set])
                                        if self.all_session_subs:
                                            self.current_session_index = min(saved_index, len(self.all_session_subs) - 1) if saved_index >= 0 else 0
                                            self.session_in_progress = True
                                            self._load_session(self.current_session_index)
                                            self.statusBar().showMessage(f"Progresso restaurado! {len(self.all_session_subs)} sessão(ões) carregada(s).", 5000)
                                        else:
                                            self.all_session_subs = []
                                            self._start_new_session()
                                    except (TypeError, IndexError, KeyError, AttributeError) as e:
                                        print(f"Erro ao restaurar progresso: {e}")
                                        self.all_session_subs = []
                                        self._start_new_session()
                                else:
                                    self.all_session_subs = []
                                    self._start_new_session()
                            return
                        except:
                            if os.path.exists(temp_file):
                                os.remove(temp_file)
                            raise
                    except (UnicodeDecodeError, UnicodeError):
                        continue
                # Se chegou aqui, nenhum encoding funcionou
                QMessageBox.warning(self, "Erro de Encoding", 
                    f"Não foi possível carregar a legenda '{os.path.basename(filepath)}'.\n\n"
                    "O arquivo pode estar em um formato não suportado.\n"
                    "Tente converter o arquivo para UTF-8 usando um editor de texto.")
            except Exception as e:
                QMessageBox.critical(self, "Erro Crítico", 
                    f"Não foi possível carregar o arquivo de legenda.\n\nErro: {str(e)}")
    
    def _import_video(self, *args):
        filepath, _ = QFileDialog.getOpenFileName(self, "Abrir Vídeo", "", "Vídeos (*.mp4 *.mkv *.avi)");
        if not filepath: return
        self.subtitle_mural.clear(); self.analysis_en.clear(); self.analysis_pt.clear(); self.subtitles_en = self.subtitles_pt = None; self.all_session_subs = []; self.session_in_progress = False
        self.project_name = os.path.splitext(os.path.basename(filepath))[0]; self.word_colors = self.db_manager.get_word_colors_for_project(self.project_name)
        self.current_media_id = None; self.current_episode_id = None
        self.current_video_path = filepath  # Salvar para uso no SRS com áudio
        self.current_media_category_label = "Conteúdo importado"
        self.current_subtitle_en_available = False
        self.current_subtitle_pt_available = False
        if hasattr(self, 'media_title_label'):
            display_name = os.path.splitext(os.path.basename(filepath))[0]
            self.media_title_label.setText(f"🎞️ {display_name}")
        if hasattr(self, 'media_status_label'):
            self.media_status_label.setText("Vídeo importado manualmente. Carregue legendas para desbloquear todos os recursos.")
        self._update_player_meta_labels()
        media = self.vlc_instance.media_new(filepath); self.media_player.set_media(media)
        self.lbl_subtitle_en.show(); self.lbl_subtitle_pt.show()
        self.netflix_menu.hide(); self.player_widget.show(); self.showing_menu = False
        QTimer.singleShot(1000, self._populate_audio_menu); self._play_pause()
        if not self.timer.isActive(): self.timer.start()
        # Aplicar volume salvo após carregar o vídeo
        if hasattr(self, 'volume_slider'):
            QTimer.singleShot(500, lambda: self._set_volume(self.volume_slider.value()))

    def _import_subtitles(self, lang):
        if not self.project_name: QMessageBox.warning(self, "Aviso", "Por favor, importe um vídeo primeiro."); return
        filepath, _ = QFileDialog.getOpenFileName(self, f"Importar Legenda {lang.upper()}", "", "Legendas (*.srt)")
        if not filepath: return
        # Lista expandida de encodings (CORREÇÃO ENCODING)
        encodings_to_try = [
            'utf-8', 
            'latin-1',
            'windows-1252', 
            'cp1252',
            'iso-8859-1',
            'utf-16',
            'utf-16-le',
            'utf-16-be',
            'cp1250',
            'cp1251',
            'mbcs'
        ]
        loaded_subs = None
        successful_encoding = None
        for encoding in encodings_to_try:
            try: 
                loaded_subs = pysrt.open(filepath, encoding=encoding)
                successful_encoding = encoding
                print(f"Sucesso: Legenda '{os.path.basename(filepath)}' carregada com encoding '{encoding}'.")
                break
            except (UnicodeDecodeError, UnicodeError, LookupError):
                # Silenciar erros de encoding
                continue
            except Exception as e:
                # Outros erros podem ser ignorados
                continue
        if loaded_subs:
            if lang == 'en': 
                self.subtitles_en = loaded_subs
                # Carregar ajustes de timing
                self._load_subtitle_timing_adjustments()
                self.all_session_subs = []
                self._start_new_session()
            else: self.subtitles_pt = loaded_subs
            
            if lang == 'en':
                self.current_subtitle_en_available = True
            else:
                self.current_subtitle_pt_available = True
            self._update_player_meta_labels()
            if hasattr(self, 'media_status_label'):
                self.media_status_label.setText(f"Legenda {lang.upper()} carregada com sucesso.")
            # Salvar a legenda no banco de dados se houver um projeto ativo
            if hasattr(self, 'current_media_id') and self.current_media_id:
                if hasattr(self, 'current_episode_id') and self.current_episode_id:
                    # É um episódio de série
                    if lang == 'en':
                        self.db_manager.update_episode_subtitles(self.current_episode_id, subtitle_en_path=filepath)
                    else:
                        self.db_manager.update_episode_subtitles(self.current_episode_id, subtitle_pt_path=filepath)
                else:
                    # É um filme
                    if lang == 'en':
                        self.db_manager.update_media_item(self.current_media_id, subtitle_en_path=filepath)
                    else:
                        self.db_manager.update_media_item(self.current_media_id, subtitle_pt_path=filepath)
                self.statusBar().showMessage(f"Legenda {lang.upper()} carregada e salva no projeto.", 5000)
            else:
                self.statusBar().showMessage(f"Legenda {lang.upper()} carregada.", 5000)
        else: QMessageBox.critical(self, "Erro Crítico", f"Não foi possível carregar o arquivo de legenda '{os.path.basename(filepath)}'.")

    def _get_subtitle_index(self, sub):
        """Converte o índice da legenda para int, removendo BOM e caracteres não numéricos."""
        if not hasattr(sub, 'index'):
            return 0
        try:
            # Remove BOM UTF-8 (\ufeff) e outros caracteres não numéricos
            index_str = str(sub.index).replace('\ufeff', '').strip()
            # Extrai apenas os dígitos
            index_str = ''.join(filter(str.isdigit, index_str))
            return int(index_str) if index_str else 0
        except (ValueError, AttributeError):
            return 0

    def _start_new_session(self):
        if not self.subtitles_en: return
        self.session_in_progress = True; num_subs = 0
        items = ["10 Legendas", "20 Legendas", "30 Legendas", "50 Legendas", "Personalizado..."]
        item, ok = QInputDialog.getItem(self, "Nova Sessão de Estudo", "Quantas legendas você quer dominar nesta sessão?", items, 0, False)
        if not (ok and item): self.session_in_progress = False; return
        if "Personalizado" in item:
            num, ok_num = QInputDialog.getInt(self, "Meta Personalizada", "Digite o número de legendas:", 25, 1, len(self.subtitles_en) - sum(len(s[0]) for s in self.all_session_subs))
            if ok_num: num_subs = num
            else: self.session_in_progress = False; return
        else: num_subs = int(re.search(r'\d+', item).group())
        start_index = sum(len(s[0]) for s in self.all_session_subs); end_index = start_index + num_subs
        session_chunk = self.subtitles_en[start_index:end_index]
        if not session_chunk: self.session_in_progress = False; QMessageBox.information(self, "Fim", "Você já estudou todas as legendas do filme!"); return
        self.all_session_subs.append([session_chunk, set()]); self.current_session_index = len(self.all_session_subs) - 1
        self._load_session(self.current_session_index)
        self._save_study_progress()

    def _save_study_progress(self):
        """Salva o progresso da sessão de estudo no banco de dados."""
        if not self.project_name or not self.all_session_subs:
            return
        try:
            # Converter sessões para formato serializável (usar índices das legendas)
            session_data = []
            for session_chunk, mastered_set in self.all_session_subs:
                if not session_chunk:
                    continue
                # Salvar índices das legendas (sub.index - 1 porque pysrt usa index 1-based)
                chunk_indices = [self._get_subtitle_index(sub) - 1 for sub in session_chunk if hasattr(sub, 'index')]
                mastered_list = list(mastered_set) if isinstance(mastered_set, set) else []
                if chunk_indices:
                    session_data.append([chunk_indices, mastered_list])
            if session_data:
                self.db_manager.save_study_progress(
                    self.project_name, 
                    session_data, 
                    set(), 
                    max(0, self.current_session_index)
                )
        except Exception as e:
            print(f"Erro ao salvar progresso: {e}")

    def _navigate_session(self, direction):
        target_index = self.current_session_index + direction
        if 0 <= target_index < len(self.all_session_subs): self.current_session_index = target_index; self._load_session(self.current_session_index)
        elif target_index >= len(self.all_session_subs): self._start_new_session()

    def _load_session(self, session_index):
        if not (0 <= session_index < len(self.all_session_subs)): return
        session_data = self.all_session_subs[session_index]; self.session_subs, self.mastered_subs_indices = session_data
        self.session_goal = len(self.session_subs); self.subtitle_mural.clear(); self.last_sync_index = -1
        for idx, sub in enumerate(self.session_subs):
            sub_idx = self._get_subtitle_index(sub)
            item = QListWidgetItem(f"{sub.index}. {sub.text_without_tags.replace(os.linesep, ' ')}"); item.setData(Qt.ItemDataRole.UserRole, idx)
            # Verificar se está dominada usando o índice do arquivo SRT (como está salvo)
            if (sub_idx - 1) in self.mastered_subs_indices: 
                item.setBackground(QColor("#e50914"));  # Vermelho Netflix para frases dominadas
                item.setForeground(QColor("#ffffff"))  # Texto branco para contraste
            self.subtitle_mural.addItem(item)
        # Garantir que cores sejam aplicadas após adicionar todos os itens
        QTimer.singleShot(50, lambda: self._apply_mastered_colors())
        self._update_session_dashboard(); self._update_progress_dashboard()
        self.btn_prev_session.setEnabled(session_index > 0); is_session_complete = len(self.mastered_subs_indices) == self.session_goal
        self.btn_next_session.setEnabled(is_session_complete or session_index < len(self.all_session_subs) - 1)
        if self.subtitle_mural.count() > 0: self.subtitle_mural.setCurrentRow(0); self._jump_to_subtitle(self.subtitle_mural.item(0))
        self._save_study_progress()
        
    def _update_progress_dashboard(self):
        # Função mantida para compatibilidade, mas não faz mais nada
        pass
        
    def _update_session_dashboard(self):
        mastered_count = len(self.mastered_subs_indices)
        self.session_progress_label.setText(f"Sessão {self.current_session_index + 1}/{len(self.all_session_subs)} | Dominadas: {mastered_count}/{self.session_goal}")
        progress_pct = (mastered_count / self.session_goal) * 100 if self.session_goal > 0 else 0; self.session_progress_bar.setValue(int(progress_pct))
        is_session_complete = mastered_count == self.session_goal
        self.btn_next_session.setEnabled(is_session_complete or self.current_session_index < len(self.all_session_subs) - 1)
        if is_session_complete and self.session_goal > 0: self._show_notification("🏆 Sessão Concluída!")
    

    def _preserve_mastered_colors(self):
        """Garante que itens dominados mantenham cor verde mesmo quando selecionados."""
        if not hasattr(self, 'mastered_subs_indices'):
            return
        # Usar QTimer para reaplicar cores após o Qt processar a seleção
        QTimer.singleShot(10, lambda: self._apply_mastered_colors())
    
    def _apply_mastered_colors(self):
        """Aplica cor verde em todos os itens dominados."""
        if not hasattr(self, 'mastered_subs_indices'):
            return
        for i in range(self.subtitle_mural.count()):
            item = self.subtitle_mural.item(i)
            if item:
                sub_index = item.data(Qt.ItemDataRole.UserRole)
                if sub_index in self.mastered_subs_indices:
                    # Forçar cor vermelha Netflix - sobrescrever qualquer estilo
                    was_selected = item.isSelected()
                    # Aplicar cor
                    item.setBackground(QColor("#e50914"))  # Vermelho Netflix para frases dominadas
                    item.setForeground(QColor("#ffffff"))  # Texto branco para contraste
                    # Forçar atualização visual
                    self.subtitle_mural.update()
                    # Se estava selecionado, manter selecionado
                    if was_selected:
                        QTimer.singleShot(5, lambda idx=i: self.subtitle_mural.setCurrentRow(idx) if idx < self.subtitle_mural.count() else None)
                else:
                    # Resetar para cor padrão se não for dominado (apenas se não estiver selecionado)
                    if not item.isSelected():
                        item.setBackground(QColor())
                        item.setForeground(QColor())

    def _show_subtitle_context_menu(self, pos):
        """Exibe menu de contexto ao clicar com botão direito em uma legenda."""
        if not self.subtitle_mural:
            return
        item = self.subtitle_mural.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        action_master = menu.addAction("Marcar como Dominada ✓")
        selected_action = menu.exec(self.subtitle_mural.mapToGlobal(pos))
        if selected_action == action_master:
            row = self.subtitle_mural.row(item)
            if row >= 0:
                self.subtitle_mural.setCurrentRow(row)
                self._master_current_subtitle()

    def _master_current_subtitle(self):
        current_item = self.subtitle_mural.currentItem()
        if not current_item: return
        sub_index = current_item.data(Qt.ItemDataRole.UserRole)
        if sub_index not in self.mastered_subs_indices: 
            self.mastered_subs_indices.add(sub_index)
            # Registrar estudo no calendário
            self.db_manager.record_study_day(subtitles_mastered=1)
            # Aplicar cor vermelha Netflix imediatamente - forçar atualização
            current_item.setBackground(QColor("#e50914"))  # Vermelho Netflix para frases dominadas
            current_item.setForeground(QColor("#ffffff"))  # Texto branco para contraste
            # Forçar atualização visual imediata
            self.subtitle_mural.repaint()
            # Reaplicar após delays para garantir que sobrescreva estilos
            QTimer.singleShot(10, lambda: self._apply_mastered_colors())
            QTimer.singleShot(50, lambda: self._apply_mastered_colors())
            QTimer.singleShot(100, lambda: self._apply_mastered_colors())
            self._update_session_dashboard()
            self._seek_subtitle(1)
            self._save_study_progress()
    
    def _populate_audio_menu(self):
        self.audio_menu.clear(); tracks = self.media_player.audio_get_track_description(); current_track_id, preferred_track_found = -1, False
        for track_id, desc_bytes in tracks:
            desc = desc_bytes.decode('utf-8', errors='ignore'); action = QAction(desc, self); action.setData(track_id); action.triggered.connect(lambda checked, t_id=track_id: self._set_audio_track(t_id)); self.audio_menu.addAction(action)
            if self.preferred_audio_lang.lower() in desc.lower(): current_track_id, preferred_track_found = track_id, True
        if not preferred_track_found and tracks: current_track_id = tracks[0][0]
        if current_track_id != -1: self._set_audio_track(current_track_id)
            
    def _set_audio_track(self, track_id):
        self.media_player.audio_set_track(track_id)
        for t_id, t_desc_bytes in self.media_player.audio_get_track_description():
            if t_id == track_id:
                desc = t_desc_bytes.decode('utf-8', errors='ignore').lower()
                if 'english' in desc: self.db_manager.save_setting('preferred_audio_lang', 'english')
                elif 'portugu' in desc: self.db_manager.save_setting('preferred_audio_lang', 'portuguese')
                break

    def _play_pause(self):
        if not self.media_player.get_media(): return
        if self.media_player.is_playing(): 
            self.media_player.pause()
            self.btn_play_pause.setText("▶ Play")
            # Cancelar timer de pausa automática se o vídeo for pausado manualmente
            if self.subtitle_pause_timer is not None:
                self.subtitle_pause_timer.stop()
                self.subtitle_pause_timer = None
        else: 
            self.media_player.play()
            self.btn_play_pause.setText("❚❚ Pause")
            # Garantir que o volume está aplicado (MELHORIA 3)
            if hasattr(self, 'volume_slider'):
                self._set_volume(self.volume_slider.value())

    def _set_position(self, value): self.media_player.set_position(value / 1000.0)

    def _jump_to_subtitle(self, item):
        sub_index = item.data(Qt.ItemDataRole.UserRole)
        # sub_index agora é a posição na lista session_subs (0-based)
        sub_en = None
        if hasattr(self, 'session_subs') and self.session_subs and isinstance(sub_index, int):
            if 0 <= sub_index < len(self.session_subs):
                sub_en = self.session_subs[sub_index]
        # Se não encontrou na sessão, tentar buscar em self.subtitles_en como fallback
        if not sub_en and self.subtitles_en and isinstance(sub_index, int) and 0 <= sub_index < len(self.subtitles_en):
            sub_en = self.subtitles_en[sub_index]
        
        if sub_en:
            # Salvar o índice da legenda atual
            self.current_subtitle_index = sub_index
            
            formatted_text = self._format_en_subtitle(sub_en.text_without_tags); self.analysis_en.setHtml(formatted_text)
            sub_pt_text = self._get_subtitle_text_at(self.subtitles_pt, sub_en.start.ordinal)
            if sub_pt_text:
                self.current_subtitle_pt_text = sub_pt_text
                self.analysis_pt.setText(sub_pt_text)
            else:
                # Tentar buscar pelo índice ordinal
                try:
                    if self.subtitles_pt and sub_en.start.ordinal > 0:
                        idx = sub_en.start.ordinal - 1
                        if 0 <= idx < len(self.subtitles_pt):
                            sub_pt = self.subtitles_pt[idx]
                            if sub_pt:
                                self.current_subtitle_pt_text = sub_pt.text_without_tags
                                self.analysis_pt.setText(sub_pt.text_without_tags)
                            else:
                                self.current_subtitle_pt_text = "Tradução não disponível"
                                self.analysis_pt.setText("Tradução não disponível")
                        else:
                            self.current_subtitle_pt_text = "Tradução não disponível"
                            self.analysis_pt.setText("Tradução não disponível")
                    else:
                        self.current_subtitle_pt_text = "Tradução não disponível"
                        self.analysis_pt.setText("Tradução não disponível")
                except:
                    self.current_subtitle_pt_text = "Tradução não disponível"
                    self.analysis_pt.setText("Tradução não disponível")
            # Cancelar timer de pausa anterior se existir
            if self.subtitle_pause_timer is not None:
                self.subtitle_pause_timer.stop()
                self.subtitle_pause_timer = None
            
            # Verificar se o vídeo já está tocando antes de mudar o tempo
            was_playing = self.media_player.is_playing()
            
            # Aplicar ajustes de timing individuais + offset global
            start_time = self._get_adjusted_subtitle_time(sub_en, 'start')
            global_start_offset = int(self.db_manager.load_setting('subtitle_start_offset', 0))
            start_time = max(0, start_time + global_start_offset)
            self.media_player.set_time(start_time)
            
            if self.loop_mode_active:
                if not self.media_player.is_playing(): self._play_pause()
            else:
                # Se o vídeo não estava tocando, iniciar
                if not was_playing:
                    self._play_pause()
                # Se o vídeo já estava tocando, deixar continuar tocando
                # Agendar pausa apenas no fim da legenda (com ajustes individuais + offset global)
                end_time = self._get_adjusted_subtitle_time(sub_en, 'end')
                global_end_offset = int(self.db_manager.load_setting('subtitle_end_offset', 0))
                end_time = end_time + global_end_offset
                duration = max(0, end_time - start_time)
                if duration > 0:
                    self.subtitle_pause_timer = QTimer(self)
                    self.subtitle_pause_timer.setSingleShot(True)
                    self.subtitle_pause_timer.timeout.connect(self._pause_after_subtitle)
                    self.subtitle_pause_timer.start(duration)
        else:
            # Se não encontrou a legenda, não fazer nada
            return

    def _adjust_subtitle_timing(self, timing_type, adjustment_ms):
        """Ajusta o timing de início ou fim da legenda atual."""
        if not hasattr(self, 'current_subtitle_index') or self.current_subtitle_index is None:
            QMessageBox.warning(self, "Aviso", "Nenhuma legenda selecionada.")
            return
        
        # Obter a legenda atual
        sub_en = None
        if hasattr(self, 'session_subs') and self.session_subs:
            if 0 <= self.current_subtitle_index < len(self.session_subs):
                sub_en = self.session_subs[self.current_subtitle_index]
        
        if not sub_en:
            QMessageBox.warning(self, "Aviso", "Legenda não encontrada.")
            return
        
        # Obter o índice real da legenda no arquivo SRT
        sub_idx = self._get_subtitle_index(sub_en)
        sub_key = sub_idx - 1  # 0-based
        
        # Inicializar ajustes para esta legenda se não existir
        if sub_key not in self.subtitle_timing_adjustments:
            self.subtitle_timing_adjustments[sub_key] = {'start_offset': 0, 'end_offset': 0}
        
        # Aplicar ajuste
        if timing_type == 'start':
            self.subtitle_timing_adjustments[sub_key]['start_offset'] += adjustment_ms
            new_offset = self.subtitle_timing_adjustments[sub_key]['start_offset']
            self._show_notification(f"Start ajustado: {new_offset:+d}ms", 2000)
        else:  # 'end'
            self.subtitle_timing_adjustments[sub_key]['end_offset'] += adjustment_ms
            new_offset = self.subtitle_timing_adjustments[sub_key]['end_offset']
            self._show_notification(f"End ajustado: {new_offset:+d}ms", 2000)
        
        # Salvar ajustes no banco de dados
        self._save_subtitle_timing_adjustments()
        
        # Reposicionar o vídeo com o novo timing
        self._jump_to_subtitle(self.subtitle_mural.currentItem())
    
    def _save_subtitle_timing_adjustments(self):
        """Salva os ajustes de timing no banco de dados."""
        if not self.project_name:
            return
        try:
            import json
            adjustments_json = json.dumps(self.subtitle_timing_adjustments)
            self.db_manager.save_setting(f'subtitle_timing_{self.project_name}', adjustments_json)
        except Exception as e:
            print(f"Erro ao salvar ajustes de timing: {e}")
    
    def _load_subtitle_timing_adjustments(self):
        """Carrega os ajustes de timing do banco de dados."""
        if not self.project_name:
            self.subtitle_timing_adjustments = {}
            return
        try:
            import json
            adjustments_json = self.db_manager.load_setting(f'subtitle_timing_{self.project_name}', '{}')
            self.subtitle_timing_adjustments = json.loads(adjustments_json) if adjustments_json else {}
            # Converter chaves de string para int
            self.subtitle_timing_adjustments = {int(k): v for k, v in self.subtitle_timing_adjustments.items()}
        except Exception as e:
            print(f"Erro ao carregar ajustes de timing: {e}")
            self.subtitle_timing_adjustments = {}
    
    def _get_adjusted_subtitle_time(self, sub, time_type):
        """Retorna o tempo ajustado (start ou end) de uma legenda."""
        if not sub:
            return None
        sub_idx = self._get_subtitle_index(sub)
        sub_key = sub_idx - 1  # 0-based
        
        if time_type == 'start':
            base_time = sub.start.ordinal
            offset = self.subtitle_timing_adjustments.get(sub_key, {}).get('start_offset', 0)
        else:  # 'end'
            base_time = sub.end.ordinal
            offset = self.subtitle_timing_adjustments.get(sub_key, {}).get('end_offset', 0)
        
        return max(0, base_time + offset)

    def _pause_after_subtitle(self):
        """Pausa o vídeo após o fim da legenda, apenas se ainda estiver tocando."""
        if self.media_player.is_playing() and not self.loop_mode_active:
            self._play_pause()
    
    def _seek_forward(self): self.media_player.set_time(self.media_player.get_time() + 5000)
    def _seek_backward(self): self.media_player.set_time(self.media_player.get_time() - 5000)
    
    def _swap_subtitles_position(self): 
        self.is_en_on_top = not self.is_en_on_top
        self.resizeEvent(None)
    
    def _seek_subtitle(self, direction):
        if not self.subtitle_mural.count(): return
        current_row = self.subtitle_mural.currentRow(); target_row = current_row + direction
        if 0 <= target_row < self.subtitle_mural.count(): self.subtitle_mural.setCurrentRow(target_row); self._jump_to_subtitle(self.subtitle_mural.item(target_row))


    def _update_ui(self):
        if not self.media_player.get_media(): return
        current_ms = self.media_player.get_time(); current_sub = self._get_subtitle_obj_at(self.subtitles_en, current_ms)
        if self.loop_mode_active and current_sub and self.media_player.is_playing():
            if current_ms >= current_sub.end.ordinal: self.media_player.set_time(current_sub.start.ordinal)
        if self.media_player.is_playing():
            position = self.media_player.get_position(); self.progress_slider.setValue(int(position * 1000))
            total_ms = self.media_player.get_length(); self.lbl_time.setText(f"{self._ms_to_time(current_ms)} / {self._ms_to_time(total_ms)}")
            # Salvar posição automaticamente a cada 5 segundos
            if self.current_media_id and abs(current_ms - self.last_saved_position) > 5000:
                if self.current_episode_id:
                    self.db_manager.update_episode_last_position(self.current_episode_id, current_ms)
                else:
                    self.db_manager.update_media_last_position(self.current_media_id, current_ms)
                self.last_saved_position = current_ms
            if self.session_in_progress and self.all_session_subs:
                current_session_chunk = self.all_session_subs[self.current_session_index][0]
                if current_session_chunk:
                    last_sub_of_session = current_session_chunk[-1]
                    if current_ms > last_sub_of_session.end.ordinal and self.media_player.is_playing(): self._play_pause(); self._update_session_dashboard()
            if current_sub:
                sub_index = self._get_subtitle_index(current_sub) - 1
                if sub_index != self.last_sync_index:
                    for row in range(self.subtitle_mural.count()):
                        if self.subtitle_mural.item(row).data(Qt.ItemDataRole.UserRole) == sub_index: self.subtitle_mural.setCurrentRow(row); self.last_sync_index = sub_index; break
                sub_en_text = current_sub.text_without_tags
            else: sub_en_text = ""
            sub_pt_text = self._get_subtitle_text_at(self.subtitles_pt, current_ms)
            # Garantir que legendas EN sempre sejam mostradas (CORREÇÃO LEGENDAS)
            if sub_en_text:
                self.lbl_subtitle_en.setText(self._format_en_subtitle(sub_en_text))
                self.lbl_subtitle_en.show()
            else:
                self.lbl_subtitle_en.hide()
            # Aplicar visibilidade configurada (CONFIGURAÇÕES)
            show_both = self.db_manager.load_setting('show_both_subtitles', 'true') == 'true'
            if show_both and sub_pt_text:
                self.lbl_subtitle_pt.setText(sub_pt_text)
                self.lbl_subtitle_pt.show()
            else:
                self.lbl_subtitle_pt.hide()

    def _ms_to_time(self, ms): return str(timedelta(milliseconds=ms)).split('.')[0].zfill(8) if ms >= 0 else "00:00:00"
    def _get_subtitle_obj_at(self, subtitles, time_ms):
        """Busca legenda no tempo especificado, considerando ajustes de timing."""
        if not subtitles: return None
        try: 
            # Primeiro, buscar normalmente
            sub_file = subtitles.at(time_ms)
            if not sub_file:
                # Se não encontrou normalmente, verificar se algum ajuste de timing inclui este tempo
                if hasattr(self, 'subtitle_timing_adjustments') and self.subtitle_timing_adjustments:
                    for other_sub in subtitles:
                        other_idx = self._get_subtitle_index(other_sub)
                        other_key = other_idx - 1
                        if other_key in self.subtitle_timing_adjustments:
                            adj = self.subtitle_timing_adjustments[other_key]
                            start_adj = other_sub.start.ordinal + adj.get('start_offset', 0)
                            end_adj = other_sub.end.ordinal + adj.get('end_offset', 0)
                            if start_adj <= time_ms <= end_adj:
                                return other_sub
                return None
            
            sub = sub_file[0]
            
            # Verificar se há ajustes de timing que afetam esta busca
            sub_idx = self._get_subtitle_index(sub)
            sub_key = sub_idx - 1  # 0-based
            
            if hasattr(self, 'subtitle_timing_adjustments') and sub_key in self.subtitle_timing_adjustments:
                adj = self.subtitle_timing_adjustments[sub_key]
                start_adj = sub.start.ordinal + adj.get('start_offset', 0)
                end_adj = sub.end.ordinal + adj.get('end_offset', 0)
                # Se o tempo está dentro do range ajustado, retornar esta legenda
                if start_adj <= time_ms <= end_adj:
                    return sub
                # Se o tempo está fora do range ajustado, verificar outras legendas
                else:
                    for other_sub in subtitles:
                        other_idx = self._get_subtitle_index(other_sub)
                        other_key = other_idx - 1
                        if other_key in self.subtitle_timing_adjustments:
                            adj = self.subtitle_timing_adjustments[other_key]
                            start_adj = other_sub.start.ordinal + adj.get('start_offset', 0)
                            end_adj = other_sub.end.ordinal + adj.get('end_offset', 0)
                            if start_adj <= time_ms <= end_adj:
                                return other_sub
            
            return sub
        except (IndexError, ValueError): return None
    def _get_subtitle_text_at(self, subtitles, time_ms): sub = self._get_subtitle_obj_at(subtitles, time_ms); return sub.text_without_tags if sub else ""

    def _format_en_subtitle(self, text):
        if not text: return ""
        if not self.word_colors: return text
        colored_words = [f"<span style='color:{self.word_colors.get(self._clean_word(w))};'>{w}</span>" if self.word_colors.get(self._clean_word(w)) else w for w in text.split()]
        return " ".join(colored_words)
    
    def _show_main_subtitle_context_menu(self, pos):
        if not self.project_name or not self.lbl_subtitle_en.text(): return
        plain_text = re.sub(r'<[^>]+>', '', self.lbl_subtitle_en.text()); font_metrics = self.lbl_subtitle_en.fontMetrics(); word_positions = []; current_pos = 0
        for word in plain_text.split(): word_width = font_metrics.horizontalAdvance(word + ' '); word_positions.append((current_pos, current_pos + word_width, word)); current_pos += word_width
        total_width = font_metrics.horizontalAdvance(plain_text); start_x = (self.video_frame.width() - total_width) / 2; mapped_pos_x = pos.x() - self.lbl_subtitle_en.pos().x()
        for start, end, word in word_positions:
            if start + start_x <= mapped_pos_x < end + start_x:
                clean_word = self._clean_word(word)
                if clean_word: self._create_and_show_word_menu(clean_word, self.lbl_subtitle_en.mapToGlobal(pos)); break
    
    def _on_word_selection_changed(self):
        """Atualiza o painel de análise para mostrar o significado da palavra selecionada."""
        if not hasattr(self, 'current_subtitle_pt_text'):
            return
        cursor = self.analysis_en.textCursor()
        selected_text = cursor.selectedText().strip()
        
        if selected_text:
            # Há uma seleção - mostrar significado da palavra
            words = selected_text.split()
            if words:
                primary_word = self._clean_word(words[0])
                if primary_word:
                    # Buscar significado no dicionário
                    translation_data = self.db_manager.get_translation(primary_word)
                    if translation_data:
                        translation, notes = translation_data
                        meaning_text = f"<b>{primary_word}</b><br><br>{translation}"
                        if notes and notes.strip() and notes != "[Tradução Pendente]":
                            meaning_text += f"<br><br><i>{notes}</i>"
                        self.analysis_pt.setHtml(meaning_text)
                    else:
                        self.analysis_pt.setText(f"'{primary_word}' não encontrado no dicionário.")
                else:
                    self.analysis_pt.setText("Selecione uma palavra válida.")
            else:
                self.analysis_pt.setText("Selecione uma palavra.")
        else:
            # Não há seleção - restaurar tradução completa da legenda
            if self.current_subtitle_pt_text:
                self.analysis_pt.setText(self.current_subtitle_pt_text)
    
    def _show_selection_context_menu(self, pos):
        if not self.project_name: return
        cursor = self.analysis_en.textCursor(); selected_text = cursor.selectedText().strip()
        if not selected_text: return
        primary_word = self._clean_word(selected_text.split()[0])
        if primary_word: self._create_and_show_word_menu(primary_word, self.analysis_en.mapToGlobal(pos), selected_text)

    def _create_and_show_word_menu(self, primary_word, global_pos, full_selection=None):
        target_text = full_selection or primary_word; menu_ref = primary_word if len(target_text.split()) == 1 else f"{primary_word}..."
        menu = QMenu(self); green_icon = self._create_color_icon(QColor(144, 238, 144)); yellow_icon = self._create_color_icon(QColor(255, 255, 0)); red_icon = self._create_color_icon(QColor(255, 99, 71))
        action_green = QAction(green_icon, f"Fácil - '{menu_ref}'", self); action_yellow = QAction(yellow_icon, f"Médio - '{menu_ref}'", self); action_red = QAction(red_icon, f"Difícil - '{menu_ref}'", self)
        action_green.triggered.connect(lambda: self._color_selection(target_text, 'lightgreen')); action_yellow.triggered.connect(lambda: self._color_selection(target_text, 'yellow', review=True)); action_red.triggered.connect(lambda: self._color_selection(target_text, 'red', review=True))
        for action in [action_green, action_yellow, action_red]: menu.addAction(action)
        menu.addSeparator(); action_speak = QAction(f"Ouvir pronúncia de '{menu_ref}'", self); action_speak.triggered.connect(lambda: self._speak_text(target_text)); menu.addAction(action_speak)
        translation_data = self.db_manager.get_translation(primary_word)
        if translation_data: menu.addSeparator(); translation_action = QAction(f"Significado: {translation_data[0]}"); translation_action.setEnabled(False); menu.addAction(translation_action)
        menu.exec(global_pos)
    
    def _color_selection(self, selected_text, color, review=False):
        words = selected_text.split(); colored_count = 0; first_word = ""
        for word in words:
            clean_word = self._clean_word(word)
            if clean_word:
                if not first_word: first_word = clean_word
                self.word_colors[clean_word] = color; self.db_manager.set_word_color(self.project_name, clean_word, color); colored_count += 1
                if review:
                    if not self.db_manager.get_translation(clean_word): self.db_manager.add_or_update_dictionary_word(clean_word, "[Tradução Pendente]", "Adicionado automaticamente.")
                    current_sub = self._get_subtitle_obj_at(self.subtitles_en, self.media_player.get_time())
                    if current_sub:
                        sentence_en = current_sub.text_without_tags
                        sentence_pt = ""
                        
                        # Buscar legenda PT correspondente
                        if self.subtitles_pt:
                            # Método 1: Buscar pelo índice da legenda EN na lista PT
                            try:
                                sub_index = self._get_subtitle_index(current_sub)
                                if sub_index and 0 < sub_index <= len(self.subtitles_pt):
                                    sub_pt = self.subtitles_pt[sub_index - 1]  # índice 1-based
                                    if sub_pt and sub_pt.text_without_tags:
                                        sentence_pt = sub_pt.text_without_tags
                            except:
                                pass
                            
                            # Método 2: Se não encontrou, buscar pelo timestamp atual
                            if not sentence_pt or not sentence_pt.strip():
                                try:
                                    current_time = self.media_player.get_time()
                                    sub_pt = self._get_subtitle_obj_at(self.subtitles_pt, current_time)
                                    if sub_pt and sub_pt.text_without_tags:
                                        sentence_pt = sub_pt.text_without_tags
                                except:
                                    pass
                            
                            # Método 3: Buscar pelo timestamp do início da legenda EN
                            if not sentence_pt or not sentence_pt.strip():
                                try:
                                    start_ms = current_sub.start.ordinal
                                    sub_pt = self._get_subtitle_obj_at(self.subtitles_pt, start_ms)
                                    if sub_pt and sub_pt.text_without_tags:
                                        sentence_pt = sub_pt.text_without_tags
                                except:
                                    pass
                        
                        # Mensagem de fallback
                        if not sentence_pt or not sentence_pt.strip():
                            sentence_pt = "[Tradução não disponível - Carregue a legenda em português]"
                        # Obter timestamps AJUSTADOS para reprodução de áudio original
                        # Usa os ajustes de timing que o usuário configurou
                        start_time = self._get_adjusted_subtitle_time(current_sub, 'start')
                        end_time = self._get_adjusted_subtitle_time(current_sub, 'end')
                        video_path = getattr(self, 'current_video_path', None)
                        if self.db_manager.add_to_srs(sentence_en, sentence_pt, clean_word, self.project_name, start_time, end_time, video_path): 
                            self._show_notification(f"'{clean_word}' adicionado à revisão.")
        if colored_count > 0: self._show_notification(f"'{first_word}' marcada como {color.replace('light', '')}."); self._update_progress_dashboard()
        current_ms = self.media_player.get_time(); sub_en_text = self._get_subtitle_text_at(self.subtitles_en, current_ms); self.lbl_subtitle_en.setText(self._format_en_subtitle(sub_en_text))
        # Aplicar visibilidade configurada (CONFIGURAÇÕES)
        show_both = self.db_manager.load_setting('show_both_subtitles', 'true') == 'true'
        if show_both and self.subtitles_pt:
            sub_pt_text = self._get_subtitle_text_at(self.subtitles_pt, current_ms)
            self.lbl_subtitle_pt.setText(sub_pt_text or "")
            if sub_pt_text:
                self.lbl_subtitle_pt.show()
        else:
            self.lbl_subtitle_pt.hide()
        plain_analysis_text = re.sub(r'<[^>]+>', '', self.analysis_en.toHtml()).strip().replace('\n', ' ')
        if plain_analysis_text == sub_en_text: self.analysis_en.setHtml(self._format_en_subtitle(sub_en_text))

    def _toggle_loop(self):
        self.loop_mode_active = self.btn_loop.isChecked()
        if self.loop_mode_active:
            self._show_notification("Modo de Repetição Ativado.")
            # Cancelar timer de pausa automática quando loop é ativado
            if self.subtitle_pause_timer is not None:
                self.subtitle_pause_timer.stop()
                self.subtitle_pause_timer = None
            if not self.media_player.is_playing(): self._play_pause()
            current_ms = self.media_player.get_time(); current_sub = self._get_subtitle_obj_at(self.subtitles_en, current_ms)
            if current_sub: self.media_player.set_time(current_sub.start.ordinal)
        else: self._show_notification("Modo de Repetição Desativado.")

    def _disable_loop(self): self.loop_mode_active = False; self.btn_loop.setChecked(False)
    def _speak_selection(self):
        """Repete a frase ou palavra selecionada (MELHORIA 2)."""
        # Tentar pegar texto selecionado do editor de análise
        cursor = self.analysis_en.textCursor()
        selected_text = cursor.selectedText().strip()
        
        # Se não houver seleção, pegar a legenda atual
        if not selected_text:
            current_ms = self.media_player.get_time()
            current_sub = self._get_subtitle_obj_at(self.subtitles_en, current_ms)
            if current_sub:
                selected_text = current_sub.text_without_tags
        
        # Se ainda não houver texto, pegar da legenda flutuante
        if not selected_text:
            plain_text = re.sub(r'<[^>]+>', '', self.lbl_subtitle_en.text())
            selected_text = plain_text.strip()
        
        if selected_text:
            self._speak_text(selected_text)
        else:
            self._show_notification("Nenhum texto selecionado para repetir.")
    
    def _practice_pronunciation(self):
        """Pratica pronúncia comparando o que o usuário fala com a legenda selecionada em tempo real."""
        if self.is_recording_pronunciation:
            # Parar gravação - definir flag primeiro (isso fará o loop parar)
            print("[DEBUG] Parando gravação...")
            self.is_recording_pronunciation = False
            
            # Parar o reconhecimento em background
            if self.pronunciation_stop_listening:
                try:
                    stop_func = self.pronunciation_stop_listening
                    self.pronunciation_stop_listening = None
                    # Parar de forma não-bloqueante
                    stop_func(wait_for_stop=False)
                    print("[DEBUG] Função de parada chamada")
                except Exception as e:
                    print(f"[ERRO] Erro ao parar: {e}")
                    import traceback
                    traceback.print_exc()
            
            # Atualizar UI imediatamente
            self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤")
            self.btn_practice_pronunciation.setStyleSheet("")
            self.pronunciation_realtime_label.hide()
            
            # Processar resultado final após um pequeno delay para garantir que tudo parou
            def process_result():
                if self.recognized_text_so_far:
                    # Obter texto alvo
                    selected_text = None
                    cursor = self.analysis_en.textCursor()
                    selected_text = cursor.selectedText().strip()
                    if not selected_text:
                        current_ms = self.media_player.get_time()
                        current_sub = self._get_subtitle_obj_at(self.subtitles_en, current_ms)
                        if current_sub:
                            selected_text = current_sub.text_without_tags
                    if not selected_text:
                        plain_text = re.sub(r'<[^>]+>', '', self.lbl_subtitle_en.text())
                        selected_text = plain_text.strip()
                    
                    if selected_text:
                        clean_text = re.sub(r'<[^>]+>', '', selected_text).strip()
                        clean_text = clean_text.replace('"', '').replace("'", "").replace('\n', ' ')
                        similarity = self._compare_texts(clean_text, self.recognized_text_so_far)
                        self._show_pronunciation_result(clean_text, self.recognized_text_so_far, similarity)
                
                # Resetar
                self.pronunciation_realtime_label.setText("")
                self.recognized_text_so_far = ""
                self._show_notification("Gravação finalizada.")
            
            QTimer.singleShot(300, process_result)
            return
        
        # Obter texto da legenda atual
        selected_text = None
        
        # Tentar pegar texto selecionado do editor de análise
        cursor = self.analysis_en.textCursor()
        selected_text = cursor.selectedText().strip()
        
        # Se não houver seleção, pegar a legenda atual
        if not selected_text:
            current_ms = self.media_player.get_time()
            current_sub = self._get_subtitle_obj_at(self.subtitles_en, current_ms)
            if current_sub:
                selected_text = current_sub.text_without_tags
        
        # Se ainda não houver texto, pegar da legenda flutuante
        if not selected_text:
            plain_text = re.sub(r'<[^>]+>', '', self.lbl_subtitle_en.text())
            selected_text = plain_text.strip()
        
        if not selected_text:
            self._show_notification("Nenhuma legenda selecionada para praticar.")
            return
        
        # Limpar texto
        clean_text = re.sub(r'<[^>]+>', '', selected_text).strip()
        clean_text = clean_text.replace('"', '').replace("'", "").replace('\n', ' ')
        
        if not clean_text:
            self._show_notification("Nenhuma legenda válida para praticar.")
            return
        
        # Verificar dependências ANTES de iniciar a gravação
        try:
            import speech_recognition as sr
        except ImportError:
            error_msg = (
                "❌ Bibliotecas necessárias não encontradas.\n\n"
                "Para usar a prática de pronúncia, instale:\n\n"
                "pip install speech-recognition pyaudio\n\n"
                "Ou, se tiver problemas com PyAudio no Python 3.11+:\n\n"
                "pip install speech-recognition\n"
                "pip install pipwin\n"
                "pipwin install pyaudio\n\n"
                "Reinicie o programa após a instalação."
            )
            self._show_pronunciation_error_dialog(error_msg)
            return
        
        # Verificar se pyaudio está disponível (necessário para speech_recognition)
        try:
            import pyaudio
        except ImportError:
            error_msg = (
                "❌ PyAudio não encontrado.\n\n"
                "Instale com:\n\n"
                "pip install pyaudio\n\n"
                "Ou, se tiver problemas:\n\n"
                "pip install pipwin\n"
                "pipwin install pyaudio\n\n"
                "Reinicie o programa após a instalação."
            )
            self._show_pronunciation_error_dialog(error_msg)
            return
        
        # Iniciar gravação em tempo real
        self.is_recording_pronunciation = True
        self.recognized_text_so_far = ""
        self.btn_practice_pronunciation.setText("⏹️ Parar Gravação")
        self.btn_practice_pronunciation.setStyleSheet("background-color: #e50914; color: white; font-weight: bold;")
        self.pronunciation_realtime_label.setText("🎤 Ouvindo... Fale agora!")
        self.pronunciation_realtime_label.show()
        self._show_notification("🎤 Falando... O texto aparecerá em tempo real.")
        
        # Iniciar thread de reconhecimento contínuo
        self.pronunciation_recognition_thread = threading.Thread(
            target=self._recognize_pronunciation_realtime,
            args=(clean_text,),
            daemon=True
        )
        self.pronunciation_recognition_thread.start()
    
    def _recognize_pronunciation_realtime(self, target_text):
        """Reconhece a pronúncia do usuário em tempo real, atualizando o texto enquanto fala."""
        try:
            import speech_recognition as sr
        except ImportError:
            error_msg = (
                "❌ Bibliotecas necessárias não encontradas.\n\n"
                "Instale com:\n\n"
                "pip install speech-recognition pyaudio\n\n"
                "Ou, se tiver problemas com PyAudio no Python 3.11+:\n\n"
                "pip install speech-recognition\n"
                "pip install pipwin\n"
                "pipwin install pyaudio\n\n"
                "Reinicie o programa após a instalação."
            )
            QTimer.singleShot(0, lambda: self._show_pronunciation_error_dialog(error_msg))
            self.is_recording_pronunciation = False
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
            QTimer.singleShot(0, lambda: self.pronunciation_realtime_label.hide())
            return
        
        try:
            # Verificar se o microfone está disponível
            try:
                microphone = sr.Microphone()
                print(f"[DEBUG] Microfone encontrado: {microphone}")
            except Exception as e:
                error_msg = f"❌ Erro ao acessar microfone: {e}\n\nVerifique se o microfone está conectado e funcionando."
                QTimer.singleShot(0, lambda: self._show_notification(error_msg))
                self.is_recording_pronunciation = False
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
                QTimer.singleShot(0, lambda: self.pronunciation_realtime_label.hide())
                return
            
            recognizer = sr.Recognizer()
            recognizer.energy_threshold = 400
            recognizer.dynamic_energy_threshold = True
            recognizer.pause_threshold = 0.6
            
            # Ajustar para ruído ambiente
            QTimer.singleShot(0, lambda: self.pronunciation_realtime_label.setText("🎤 Ajustando microfone..."))
            try:
                with microphone as source:
                    print("[DEBUG] Ajustando ruído ambiente...")
                    recognizer.adjust_for_ambient_noise(source, duration=0.8)
                    print("[DEBUG] Ruído ambiente ajustado")
            except Exception as e:
                print(f"[ERRO] Erro ao ajustar ruído: {e}")
                # Continuar mesmo com erro
            
            QTimer.singleShot(0, lambda: self.pronunciation_realtime_label.setText("🎤 Gravando... Fale agora!"))
            print("[DEBUG] Iniciando reconhecimento...")
            
            # Usar listen_in_background que é mais responsivo
            def process_audio(recognizer, audio):
                """Processa áudio reconhecido."""
                if not self.is_recording_pronunciation:
                    return
                
                try:
                    text = recognizer.recognize_google(audio, language='en-US')
                    print(f"[DEBUG] Texto reconhecido: {text}")
                    
                    if not self.is_recording_pronunciation:
                        return
                    
                    # Atualizar texto
                    if self.recognized_text_so_far:
                        self.recognized_text_so_far += " " + text
                    else:
                        self.recognized_text_so_far = text
                    
                    # Atualizar UI
                    recognized_text = self.recognized_text_so_far
                    QTimer.singleShot(0, lambda t=recognized_text: self.pronunciation_realtime_label.setText(
                        f"🎤 Você falou:\n<b>{t}</b>"
                    ))
                    
                except sr.UnknownValueError:
                    # Não reconheceu - mostrar que está ouvindo
                    if self.is_recording_pronunciation:
                        current = self.recognized_text_so_far if self.recognized_text_so_far else "(aguardando fala...)"
                        QTimer.singleShot(0, lambda t=current: self.pronunciation_realtime_label.setText(
                            f"🎤 Ouvindo...\n<b>{t}</b>"
                        ))
                except sr.RequestError as e:
                    print(f"[ERRO] Erro de conexão: {e}")
                    if self.is_recording_pronunciation:
                        QTimer.singleShot(0, lambda: self._show_notification(f"❌ Erro de conexão: {e}"))
                        self.is_recording_pronunciation = False
                except Exception as e:
                    print(f"[ERRO] Erro no processamento: {e}")
            
            # Iniciar reconhecimento em background
            self.pronunciation_stop_listening = recognizer.listen_in_background(
                microphone,
                process_audio,
                phrase_time_limit=4
            )
            
            print("[DEBUG] Reconhecimento iniciado, aguardando fala...")
            
            # Loop para manter thread viva e verificar flag
            last_update = time.time()
            while self.is_recording_pronunciation:
                time.sleep(0.2)  # Verificar a cada 200ms
                # Atualizar UI periodicamente para mostrar que está ativo
                if time.time() - last_update > 2:
                    if self.is_recording_pronunciation:
                        current = self.recognized_text_so_far if self.recognized_text_so_far else "(aguardando fala...)"
                        QTimer.singleShot(0, lambda t=current: self.pronunciation_realtime_label.setText(
                            f"🎤 Ouvindo...\n<b>{t}</b>"
                        ))
                    last_update = time.time()
            
            # Parar reconhecimento
            print("[DEBUG] Parando reconhecimento...")
            if self.pronunciation_stop_listening:
                try:
                    self.pronunciation_stop_listening(wait_for_stop=False)
                except:
                    pass
                self.pronunciation_stop_listening = None
                
        except Exception as e:
            error_msg = f"❌ Erro: {e}"
            QTimer.singleShot(0, lambda: self._show_notification(error_msg))
            print(f"[ERRO] Erro detalhado: {e}")
            import traceback
            traceback.print_exc()
            self.is_recording_pronunciation = False
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
            QTimer.singleShot(0, lambda: self.pronunciation_realtime_label.hide())
    
    def _recognize_pronunciation(self, target_text):
        """Reconhece a pronúncia do usuário e compara com o texto alvo (método antigo - mantido para compatibilidade)."""
        try:
            import speech_recognition as sr
        except ImportError:
            error_msg = "❌ Bibliotecas necessárias não encontradas.\n\nInstale com:\npip install speech-recognition pyaudio\n\nOu use o modo online do Google Translate."
            QTimer.singleShot(0, lambda: self._show_pronunciation_error_dialog(error_msg))
            self.is_recording_pronunciation = False
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
            return
        
        try:
            recognizer = sr.Recognizer()
            microphone = sr.Microphone()
            
            # Ajustar para ruído ambiente
            with microphone as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
            
            # Gravar áudio
            QTimer.singleShot(0, lambda: self._show_notification("🎤 Ouvindo... Fale agora!", 3000))
            try:
                with microphone as source:
                    audio = recognizer.listen(source, timeout=8, phrase_time_limit=12)
            except sr.WaitTimeoutError:
                if not self.is_recording_pronunciation:
                    return
                QTimer.singleShot(0, lambda: self._show_notification("⏱️ Tempo esgotado. Tente novamente."))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
                self.is_recording_pronunciation = False
                return
            
            if not self.is_recording_pronunciation:
                return
            
            # Reconhecer usando Google Speech Recognition
            try:
                # Usar Google Speech Recognition API (requer internet)
                recognized_text = recognizer.recognize_google(audio, language='en-US')
                
                if not self.is_recording_pronunciation:
                    return
                
                # Comparar textos
                similarity = self._compare_texts(target_text, recognized_text)
                
                # Atualizar UI na thread principal
                QTimer.singleShot(0, lambda: self._show_pronunciation_result(
                    target_text, recognized_text, similarity
                ))
                
            except sr.UnknownValueError:
                QTimer.singleShot(0, lambda: self._show_notification("❌ Não foi possível entender o áudio. Tente novamente."))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
                self.is_recording_pronunciation = False
            except sr.RequestError as e:
                QTimer.singleShot(0, lambda: self._show_notification(f"❌ Erro ao conectar com serviço de reconhecimento: {e}"))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
                self.is_recording_pronunciation = False
            except Exception as e:
                QTimer.singleShot(0, lambda: self._show_notification(f"❌ Erro: {e}"))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
                QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
                self.is_recording_pronunciation = False
                
        except Exception as e:
            QTimer.singleShot(0, lambda: self._show_notification(f"❌ Erro ao gravar áudio: {e}"))
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤"))
            QTimer.singleShot(0, lambda: self.btn_practice_pronunciation.setStyleSheet(""))
            self.is_recording_pronunciation = False
    
    def _compare_texts(self, target, recognized):
        """Compara dois textos e retorna uma pontuação de similaridade (0-100).
        Usa algoritmo sofisticado similar ao Google Translate, considerando:
        - Palavras corretas (mesmo significado mesmo com variações)
        - Ordem das palavras
        - Contração/expansão de palavras (I'm vs I am)
        - Tolerância a pequenos erros de pronúncia
        """
        # Normalizar textos: minúsculas, remover pontuação
        def normalize(text):
            text = text.lower()
            # Remover pontuação mas manter espaços
            text = re.sub(r'[^\w\s\']', '', text)
            # Remover espaços extras
            text = ' '.join(text.split())
            return text
        
        # Normalizar contrações comuns
        def expand_contractions(text):
            contractions = {
                "i'm": "i am", "you're": "you are", "he's": "he is", "she's": "she is",
                "it's": "it is", "we're": "we are", "they're": "they are",
                "i've": "i have", "you've": "you have", "we've": "we have", "they've": "they have",
                "i'll": "i will", "you'll": "you will", "he'll": "he will", "she'll": "she will",
                "we'll": "we will", "they'll": "they will",
                "i'd": "i would", "you'd": "you would", "he'd": "he would", "she'd": "she would",
                "we'd": "we would", "they'd": "they would",
                "don't": "do not", "doesn't": "does not", "didn't": "did not",
                "won't": "will not", "can't": "cannot", "couldn't": "could not",
                "shouldn't": "should not", "wouldn't": "would not",
                "isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not",
                "hasn't": "has not", "haven't": "have not", "hadn't": "had not"
            }
            for contraction, expansion in contractions.items():
                text = text.replace(contraction, expansion)
            return text
        
        target_norm = normalize(target)
        recognized_norm = normalize(recognized)
        
        # Expandir contrações para comparação mais justa
        target_expanded = expand_contractions(target_norm)
        recognized_expanded = expand_contractions(recognized_norm)
        
        # Se são idênticos após normalização
        if target_norm == recognized_norm or target_expanded == recognized_expanded:
            return 100.0
        
        # Dividir em palavras
        target_words = target_expanded.split()
        recognized_words = recognized_expanded.split()
        
        total_words = len(target_words)
        if total_words == 0:
            return 0.0
        
        # Algoritmo de correspondência inteligente
        # 1. Palavras exatamente corretas
        exact_matches = 0
        target_used = [False] * len(target_words)
        recognized_used = [False] * len(recognized_words)
        
        # Primeira passada: correspondências exatas
        for i, tw in enumerate(target_words):
            for j, rw in enumerate(recognized_words):
                if not recognized_used[j] and tw == rw:
                    exact_matches += 1
                    target_used[i] = True
                    recognized_used[j] = True
                    break
        
        # 2. Correspondências parciais (para palavras similares)
        partial_matches = 0
        for i, tw in enumerate(target_words):
            if target_used[i]:
                continue
            for j, rw in enumerate(recognized_words):
                if recognized_used[j]:
                    continue
                # Verificar similaridade de strings (para erros de pronúncia)
                similarity = self._word_similarity(tw, rw)
                if similarity >= 0.8:  # 80% de similaridade
                    partial_matches += 1
                    target_used[i] = True
                    recognized_used[j] = True
                    break
        
        # 3. Calcular pontuação base
        correct_words = exact_matches + (partial_matches * 0.7)  # Correspondências parciais valem 70%
        word_score = (correct_words / total_words) * 100
        
        # 4. Bonus por ordem correta
        order_bonus = 0
        if len(target_words) > 0 and len(recognized_words) > 0:
            # Verificar ordem das primeiras palavras (mais importantes)
            min_len = min(len(target_words), len(recognized_words))
            order_matches = 0
            for i in range(min(min_len, 5)):  # Verificar até 5 primeiras palavras
                if i < len(target_words) and i < len(recognized_words):
                    if target_words[i] == recognized_words[i]:
                        order_matches += 1
            if order_matches > 0:
                order_bonus = (order_matches / min_len) * 15
        
        # 5. Penalidade por palavras extras ou faltantes (mais suave)
        extra_words = sum(1 for used in recognized_used if not used)
        missing_words = sum(1 for used in target_used if not used)
        penalty = min(25, (extra_words + missing_words) * 3)
        
        # 6. Calcular pontuação final
        final_score = max(0, word_score - penalty + order_bonus)
        final_score = min(100, final_score)
        
        return round(final_score, 1)
    
    def _word_similarity(self, word1, word2):
        """Calcula similaridade entre duas palavras usando algoritmo de Levenshtein."""
        if word1 == word2:
            return 1.0
        
        len1, len2 = len(word1), len(word2)
        if len1 == 0 or len2 == 0:
            return 0.0
        
        # Matriz de distância
        matrix = [[0] * (len2 + 1) for _ in range(len1 + 1)]
        
        # Inicializar primeira linha e coluna
        for i in range(len1 + 1):
            matrix[i][0] = i
        for j in range(len2 + 1):
            matrix[0][j] = j
        
        # Calcular distância
        for i in range(1, len1 + 1):
            for j in range(1, len2 + 1):
                cost = 0 if word1[i-1] == word2[j-1] else 1
                matrix[i][j] = min(
                    matrix[i-1][j] + 1,      # Deletar
                    matrix[i][j-1] + 1,      # Inserir
                    matrix[i-1][j-1] + cost  # Substituir
                )
        
        distance = matrix[len1][len2]
        max_len = max(len1, len2)
        similarity = 1.0 - (distance / max_len)
        
        return similarity
    
    def _show_pronunciation_result(self, target_text, recognized_text, similarity):
        """Mostra o resultado da prática de pronúncia."""
        self.is_recording_pronunciation = False
        self.btn_practice_pronunciation.setText("Praticar Pronúncia 🎤")
        self.btn_practice_pronunciation.setStyleSheet("")
        
        # Determinar se passou (similaridade >= 70%)
        passed = similarity >= 70.0
        
        if passed:
            color = "#00ff00"  # Verde
            icon = "✅"
            message = f"{icon} Excelente! Você acertou {similarity:.1f}%"
        else:
            color = "#ff4444"  # Vermelho
            icon = "❌"
            message = f"{icon} Continue praticando! Você acertou {similarity:.1f}%"
        
        # Criar diálogo com resultado
        dialog = QDialog(self)
        dialog.setWindowTitle("Resultado da Pronúncia")
        dialog.setMinimumWidth(500)
        dialog.setMinimumHeight(300)
        layout = QVBoxLayout(dialog)
        
        # Título
        title_label = QLabel(icon + " Resultado da Pronúncia")
        title_label.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {color}; padding: 10px;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # Pontuação
        score_label = QLabel(f"Similaridade: {similarity:.1f}%")
        score_label.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {color}; padding: 10px;")
        score_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(score_label)
        
        # Texto alvo
        target_label = QLabel("Texto esperado:")
        target_label.setStyleSheet("font-weight: bold; padding-top: 10px;")
        layout.addWidget(target_label)
        target_text_widget = QTextEdit(target_text)
        target_text_widget.setReadOnly(True)
        target_text_widget.setMaximumHeight(60)
        target_text_widget.setStyleSheet("background-color: #2a2a2a; padding: 5px;")
        layout.addWidget(target_text_widget)
        
        # Texto reconhecido
        recognized_label = QLabel("Você falou:")
        recognized_label.setStyleSheet("font-weight: bold; padding-top: 10px;")
        layout.addWidget(recognized_label)
        recognized_text_widget = QTextEdit(recognized_text)
        recognized_text_widget.setReadOnly(True)
        recognized_text_widget.setMaximumHeight(60)
        recognized_text_widget.setStyleSheet(f"background-color: #2a2a2a; padding: 5px; border: 2px solid {color};")
        layout.addWidget(recognized_text_widget)
        
        # Botão fechar
        btn_close = QPushButton("Fechar")
        btn_close.clicked.connect(dialog.accept)
        btn_close.setStyleSheet("padding: 8px; font-size: 14px;")
        layout.addWidget(btn_close)
        
        # Mostrar notificação também
        self._show_notification(message)
        
        # Mostrar diálogo
        dialog.exec()
    
    def _show_pronunciation_error_dialog(self, message):
        """Mostra diálogo de erro para problemas de instalação."""
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Bibliotecas Necessárias")
        dialog.setText(message)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.exec()
    
    def _speak_text(self, text):
        """Reproduz texto usando TTS - Online (Edge TTS) ou Offline (SAPI)."""
        if not text or not text.strip():
            return
        try:
            # Limpar texto de tags HTML e caracteres problemáticos
            clean_text = re.sub(r'<[^>]+>', '', text).strip()
            clean_text = clean_text.replace('"', '').replace("'", "").replace('\n', ' ')
            if not clean_text:
                return
            
            # Obter configurações de TTS
            tts_mode = self.db_manager.load_setting('tts_mode', 'online')
            saved_voice = self.db_manager.load_setting('tts_voice', 'en-US-AriaNeural')
            
            # Lista de vozes online válidas
            valid_online_voices = [
                'en-US-AriaNeural', 'en-US-GuyNeural', 'en-US-JennyNeural',
                'en-US-ChristopherNeural', 'en-US-EricNeural', 'en-US-MichelleNeural',
                'en-US-RogerNeural', 'en-US-SteffanNeural', 'en-GB-SoniaNeural',
                'en-GB-RyanNeural', 'en-AU-NatashaNeural', 'en-AU-WilliamNeural'
            ]
            
            if tts_mode == 'online':
                # Validar se a voz é uma voz online válida, senão usar padrão
                if saved_voice not in valid_online_voices:
                    saved_voice = 'en-US-AriaNeural'
                
                # Modo ONLINE - Edge TTS com CACHE (baixa 1x, toca instantâneo depois)
                def speak_online(text_to_speak, voice_id):
                    try:
                        import subprocess
                        import os
                        import vlc
                        import time
                        import hashlib
                        
                        # Criar pasta de cache se não existir
                        cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'audio_cache')
                        os.makedirs(cache_dir, exist_ok=True)
                        
                        # Gerar hash único baseado no texto + voz
                        text_hash = hashlib.md5(f"{text_to_speak}_{voice_id}".encode()).hexdigest()
                        cache_path = os.path.join(cache_dir, f"{text_hash}.mp3")
                        
                        # Verificar se já existe no cache
                        if os.path.exists(cache_path):
                            # JÁ TEM CACHE - Toca instantaneamente!
                            player = vlc.MediaPlayer(cache_path)
                            player.play()
                            time.sleep(0.1)
                            while player.is_playing():
                                time.sleep(0.05)
                            player.stop()
                            player.release()
                            return
                        
                        # NÃO TEM CACHE - Baixar e salvar
                        result = subprocess.run(
                            ['edge-tts', '--voice', voice_id, '--text', text_to_speak, '--write-media', cache_path],
                            capture_output=True,
                            timeout=15,
                            creationflags=subprocess.CREATE_NO_WINDOW
                        )
                        
                        if result.returncode != 0 or not os.path.exists(cache_path):
                            raise Exception("Falha ao gerar áudio")
                        
                        # Tocar o áudio recém-baixado
                        player = vlc.MediaPlayer(cache_path)
                        player.play()
                        time.sleep(0.15)
                        while player.is_playing():
                            time.sleep(0.05)
                        player.stop()
                        player.release()
                        
                    except Exception as e:
                        print(f"Erro TTS online: {e}. Usando offline...")
                        self._speak_offline(text_to_speak, None)
                
                thread = threading.Thread(target=speak_online, args=(clean_text, saved_voice), daemon=True)
                thread.start()
            else:
                # Modo OFFLINE - Windows SAPI
                thread = threading.Thread(target=self._speak_offline, args=(clean_text, saved_voice), daemon=True)
                thread.start()
            
        except Exception as e:
            print(f"Erro ao reproduzir texto: {e}")
            self._show_notification("Erro ao reproduzir áudio.")
    
    def _speak_offline(self, text_to_speak, voice_setting):
        """Método offline usando Windows SAPI."""
        try:
            # Método 1: Usar win32com (mais confiável)
            try:
                import win32com.client
                speaker = win32com.client.Dispatch("SAPI.SpVoice")
                
                voices = speaker.GetVoices()
                selected_voice = None
                english_voice = None
                
                # Procurar pela voz salva nas configurações
                for i in range(voices.Count):
                    voice = voices.Item(i)
                    voice_name = voice.GetDescription()
                    
                    # Se temos uma voz salva, usar ela
                    if voice_setting and voice_setting in voice_name:
                        selected_voice = voice
                        break
                    
                    # Guardar uma voz em inglês como fallback
                    if not english_voice and any(lang in voice_name.upper() for lang in ['ENGLISH', 'EN-US', 'EN-GB', 'DAVID', 'ZIRA', 'MARK']):
                        english_voice = voice
                
                # Usar voz selecionada ou inglês como fallback
                if selected_voice:
                    speaker.Voice = selected_voice
                elif english_voice:
                    speaker.Voice = english_voice
                
                speaker.Speak(text_to_speak)
                return
            except ImportError:
                pass
            except Exception as e:
                print(f"Erro win32com: {e}")
            
            # Método 2: Usar subprocess com PowerShell
            try:
                import subprocess
                safe_text = text_to_speak.replace('"', '`"').replace("'", "`'")
                ps_script = f'''
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $synth.GetInstalledVoices()
foreach ($voice in $voices) {{
    $name = $voice.VoiceInfo.Name
    if ($name -match "English|EN-US|EN-GB|David|Zira|Mark") {{
        $synth.SelectVoice($name)
        break
    }}
}}
$synth.Speak("{safe_text}")
'''
                subprocess.run(
                    ['powershell', '-NoProfile', '-Command', ps_script],
                    capture_output=True,
                    timeout=60,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                return
            except Exception as e:
                print(f"Erro PowerShell TTS: {e}")
            
            # Método 3: pyttsx3 como último recurso
            try:
                import pyttsx3
                engine = pyttsx3.init()
                voices = engine.getProperty('voices')
                for voice in voices:
                    if any(lang in voice.name.upper() for lang in ['ENGLISH', 'EN-US', 'EN-GB', 'DAVID', 'ZIRA', 'MARK']):
                        engine.setProperty('voice', voice.id)
                        break
                engine.say(text_to_speak)
                engine.runAndWait()
                engine.stop()
            except Exception as e:
                print(f"Erro pyttsx3: {e}")
            
        except Exception as e:
            print(f"Erro geral TTS offline: {e}")
    def _show_progress_dialog(self):
        """Abre diálogo com calendário de estudo e informações de streak."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Calendário de Estudo")
        dialog.setMinimumSize(600, 500)
        dialog.setStyleSheet("""
            QDialog {
                background-color: #1a1a1a;
            }
        """)
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Informações de streak
        streak_info_layout = QHBoxLayout()
        current_streak = self.db_manager.get_current_streak()
        longest_streak = self.db_manager.get_longest_streak()
        streak_label = QLabel(f"🔥 Ofensiva: {current_streak} dias")
        streak_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #ff6b35; padding: 10px;")
        longest_streak_label = QLabel(f"🏆 Recorde: {longest_streak} dias")
        longest_streak_label.setStyleSheet("font-size: 16px; color: #ffd700; padding: 10px;")
        streak_info_layout.addWidget(streak_label)
        streak_info_layout.addWidget(longest_streak_label)
        streak_info_layout.addStretch()
        layout.addLayout(streak_info_layout)
        
        # Calendário (grid de dias)
        calendar_widget = QWidget()
        calendar_grid = QGridLayout()
        calendar_grid.setSpacing(6)
        calendar_grid.setContentsMargins(10, 10, 10, 10)
        
        # Cabeçalho com dias da semana
        weekdays = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb']
        for i, day in enumerate(weekdays):
            label = QLabel(day)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("font-size: 12px; color: rgba(255,255,255,0.7); font-weight: bold; padding: 5px;")
            calendar_grid.addWidget(label, 0, i)
        
        # Criar grid de dias (últimos 30 dias, organizados em semanas)
        calendar_day_labels = []
        from datetime import timedelta
        today = datetime.now().date()
        start_date = today - timedelta(days=29)  # 30 dias total
        
        row = 1
        col = 0
        study_days = self.db_manager.get_study_days(30)
        
        for i in range(30):
            date = start_date + timedelta(days=i)
            day_label = QLabel(str(date.day))
            day_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            day_label.setMinimumSize(50, 50)
            day_label.setMaximumSize(50, 50)
            
            # Aplicar estilo baseado no estado
            if date in study_days:
                # Dia estudado - verde
                day_label.setStyleSheet("""
                    QLabel {
                        border: 2px solid #4CAF50;
                        border-radius: 6px;
                        background-color: #4CAF50;
                        color: white;
                        font-size: 13px;
                        font-weight: bold;
                    }
                """)
            elif date == today:
                # Hoje (ainda não estudado) - laranja
                day_label.setStyleSheet("""
                    QLabel {
                        border: 2px solid #ff6b35;
                        border-radius: 6px;
                        background-color: rgba(255,107,53,0.3);
                        color: white;
                        font-size: 13px;
                        font-weight: bold;
                    }
                """)
            else:
                # Dia não estudado - cinza
                day_label.setStyleSheet("""
                    QLabel {
                        border: 1px solid rgba(255,255,255,0.2);
                        border-radius: 6px;
                        background-color: rgba(50,50,50,0.5);
                        color: rgba(255,255,255,0.4);
                        font-size: 13px;
                    }
                """)
            
            calendar_grid.addWidget(day_label, row, col)
            calendar_day_labels.append((day_label, date))
            
            col += 1
            if col >= 7:
                col = 0
                row += 1
        
        calendar_widget.setLayout(calendar_grid)
        layout.addWidget(calendar_widget)
        
        # Botão fechar
        btn_close = QPushButton("Fechar")
        btn_close.clicked.connect(dialog.accept)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #e50914;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 30px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ff1a2a;
            }
        """)
        layout.addWidget(btn_close, alignment=Qt.AlignmentFlag.AlignCenter)
        
        dialog.exec()
    
    def _open_srs_dialog(self):
        if not self.project_name: QMessageBox.warning(self, "Aviso", "Por favor, importe um vídeo primeiro para ter um projeto ativo."); return
        dialog = SrsDialog(self.db_manager, self.word_colors, self.project_name, self, self.subtitles_pt); dialog.exec(); self._update_progress_dashboard()
    def _open_dict_dialog(self): dialog = DictionaryManagerDialog(self.db_manager, self); dialog.exec()
    def _open_settings_dialog(self):
        dialog = SettingsDialog(self.db_manager, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            # Aplicar configurações imediatamente após salvar (CORREÇÃO BACKGROUND)
            self._apply_subtitle_settings()
            # Forçar atualização visual das legendas (CORREÇÃO BACKGROUND)
            if hasattr(self, 'lbl_subtitle_en'):
                # Recarregar estilo forçando atualização
                self.lbl_subtitle_en.style().unpolish(self.lbl_subtitle_en)
                self.lbl_subtitle_en.style().polish(self.lbl_subtitle_en)
                self.lbl_subtitle_en.update()
            if hasattr(self, 'lbl_subtitle_pt'):
                self.lbl_subtitle_pt.style().unpolish(self.lbl_subtitle_pt)
                self.lbl_subtitle_pt.style().polish(self.lbl_subtitle_pt)
                self.lbl_subtitle_pt.update()
    
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, 'video_frame') or not self.video_frame.isVisible(): return
        if not hasattr(self, 'lbl_subtitle_en') or not hasattr(self, 'lbl_subtitle_pt'): return
        try:
            # Atualizar posição da notificação
            if hasattr(self, 'notification_label') and self.notification_label:
                self.notification_label.move(
                    int(self.geometry().x() + (self.width() - self.notification_label.width()) / 2),
                    self.geometry().y() + self.height() - 80
                )
            # Posicionar legendas conforme configuração (CONFIGURAÇÕES)
            video_pos = self.video_frame.mapToGlobal(self.video_frame.rect().topLeft())
            video_pos_local = self.video_frame.mapTo(self, self.video_frame.rect().topLeft())
            video_width = max(100, self.video_frame.width())
            video_height = max(100, self.video_frame.height())
            margin = 15
            
            # Obter posição configurada
            position = self.db_manager.load_setting('subtitle_position', 'bottom')
            show_both = self.db_manager.load_setting('show_both_subtitles', 'true') == 'true'
            
            # Calcular posições baseadas na configuração
            if position == 'top':
                # Topo: EN primeiro, PT embaixo
                en_y = video_pos_local.y() + margin
                pt_y = en_y + min(self.lbl_subtitle_en.fontMetrics().height() * 3, video_height // 4) + 5
            elif position == 'middle':
                # Meio: centralizado verticalmente
                total_height = min(self.lbl_subtitle_en.fontMetrics().height() * 3, video_height // 4) + 5 + min(self.lbl_subtitle_pt.fontMetrics().height() * 3, video_height // 4)
                center_y = video_pos_local.y() + (video_height - total_height) // 2
                en_y = center_y
                pt_y = en_y + min(self.lbl_subtitle_en.fontMetrics().height() * 3, video_height // 4) + 5
            else:  # bottom
                # Baixo: PT embaixo, EN em cima
                pt_height = min(self.lbl_subtitle_pt.fontMetrics().height() * 3, video_height // 4)
                pt_y = video_pos_local.y() + video_height - pt_height - margin
                en_y = pt_y - min(self.lbl_subtitle_en.fontMetrics().height() * 3, video_height // 4) - 5
            
            # Aplicar posições
            en_height = min(self.lbl_subtitle_en.fontMetrics().height() * 3, video_height // 4)
            pt_height = min(self.lbl_subtitle_pt.fontMetrics().height() * 3, video_height // 4)
            
            self.lbl_subtitle_en.resize(video_width - (margin * 2), en_height)
            self.lbl_subtitle_en.move(video_pos_local.x() + margin, en_y)
            
            if show_both:
                self.lbl_subtitle_pt.resize(video_width - (margin * 2), pt_height)
                self.lbl_subtitle_pt.move(video_pos_local.x() + margin, pt_y)
            else:
                # Se não mostrar ambas, esconder PT
                self.lbl_subtitle_pt.hide()
            
            # Garantir que as legendas fiquem visíveis
            self.lbl_subtitle_en.raise_()
            self.lbl_subtitle_pt.raise_()
        except (AttributeError, RuntimeError) as e:
            # Ignorar erros durante redimensionamento
            pass
        
    def closeEvent(self, event):
        """Salva progresso antes de fechar o aplicativo."""
        try:
            # Salvar posição do vídeo
            if self.current_media_id and self.media_player.get_media():
                current_pos = self.media_player.get_time()
                if self.current_episode_id:
                    self.db_manager.update_episode_last_position(self.current_episode_id, current_pos)
                else:
                    self.db_manager.update_media_last_position(self.current_media_id, current_pos)
            # Salvar progresso da sessão de estudo
            self._save_study_progress()
        except Exception as e:
            print(f"Erro ao salvar ao fechar: {e}")
        finally:
            # Cancelar timer de pausa automática antes de fechar
            if hasattr(self, 'subtitle_pause_timer') and self.subtitle_pause_timer is not None:
                self.subtitle_pause_timer.stop()
                self.subtitle_pause_timer = None
            self.media_player.stop()
            self.timer.stop()
            self.db_manager.close()
            event.accept()

# ==============================================================================
# 5. PONTO DE ENTRADA DA APLICAÇÃO
# ==============================================================================
if __name__ == '__main__':
    # Suprimir avisos do Qt sobre monitor (CORREÇÃO)
    import warnings
    import logging
    logging.getLogger().setLevel(logging.ERROR)
    os.environ['QT_LOGGING_RULES'] = '*.debug=false'
    
    if sys.platform.startswith('win32'):
        try: os.add_dll_directory(r'C:\Program Files\VideoLAN\VLC')
        except Exception as e: print(f"Aviso: Não foi possível adicionar o diretório do VLC. Verifique se está instalado. Erro: {e}")
    app = QApplication(sys.argv); app.setStyle('Fusion')
    dark_palette = QPalette()
    dark_palette.setColor(QPalette.ColorRole.Window, QColor(53, 53, 53)); dark_palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white); dark_palette.setColor(QPalette.ColorRole.Base, QColor(25, 25, 25)); dark_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(53, 53, 53)); dark_palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.white); dark_palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white); dark_palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white); dark_palette.setColor(QPalette.ColorRole.Button, QColor(53, 53, 53)); dark_palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white); dark_palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red); dark_palette.setColor(QPalette.ColorRole.Link, QColor(42, 130, 218)); dark_palette.setColor(QPalette.ColorRole.Highlight, QColor(42, 130, 218)); dark_palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black); app.setPalette(dark_palette)
    player = CineglotPro(); player.show(); sys.exit(app.exec())
