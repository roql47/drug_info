#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
약물 정보 관리 시스템
DUR 정보 텍스트를 분석하여 장기간 복용중인 약물의 남은 일수를 계산
"""

import customtkinter as ctk
from tkinter import ttk, messagebox
import tkinter as tk
from datetime import datetime, timedelta
from collections import defaultdict
import json
import os
import re
import threading
import time
from google import genai
from dotenv import load_dotenv
import xml.etree.ElementTree as ET


class DrugParser:
    """약물 데이터 파싱 및 분석 클래스"""
    
    def __init__(self):
        self.raw_data = []
        self.grouped_drugs = {}
        
    def parse_text(self, text):
        """텍스트 데이터를 파싱하여 약물 정보 추출"""
        self.raw_data = []
        lines = text.strip().split('\n')
        
        current_date = None  # 현재 조제일자를 저장
        
        for line in lines:
            # 빈 줄이나 헤더 라인 건너뛰기
            if not line.strip() or line.strip().startswith('조제일자'):
                continue
            
            # 공백으로 구분하여 필드 추출
            parts = line.strip().split()
            
            if len(parts) < 8:
                continue
            
            try:
                # 첫 번째 필드가 8자리 숫자인지 확인 (조제일자)
                if len(parts[0]) == 8 and parts[0].isdigit():
                    # 조제일자가 있는 경우
                    current_date = datetime.strptime(parts[0], '%Y%m%d')
                    
                    # 역순으로 파싱 (성분명이 여러 단어일 수 있음)
                    if len(parts) > 8:
                        # 성분코드가 있는 경우
                        성분코드 = parts[-1]
                        일수 = int(parts[-2])
                        횟수 = parts[-3]
                        함량 = parts[-4]
                        투약량 = parts[-5]
                        # 성분명: 약품명(parts[2]) 다음부터 투약량 이전까지
                        성분명 = ' '.join(parts[3:-5])
                    else:
                        # 성분코드가 없는 경우 (최소 8개)
                        성분코드 = ''
                        일수 = int(parts[-1])
                        횟수 = parts[-2]
                        함량 = parts[-3]
                        투약량 = parts[-4]
                        # 성분명: 약품명(parts[2]) 다음부터 투약량 이전까지
                        성분명 = ' '.join(parts[3:-4])
                    
                    drug_info = {
                        '조제일자': current_date,
                        '약품코드': parts[1],
                        '약품명': parts[2],
                        '성분명': 성분명,
                        '투약량': 투약량,
                        '함량': 함량,
                        '횟수': 횟수,
                        '일수': 일수,
                        '성분코드': 성분코드
                    }
                    self.raw_data.append(drug_info)
                else:
                    # 조제일자가 없는 경우 (이전 조제일자 사용)
                    if current_date:
                        # 역순으로 파싱 (성분명이 여러 단어일 수 있음)
                        if len(parts) > 7:
                            # 성분코드가 있는 경우
                            성분코드 = parts[-1]
                            일수 = int(parts[-2])
                            횟수 = parts[-3]
                            함량 = parts[-4]
                            투약량 = parts[-5]
                            # 성분명: 약품명(parts[1]) 다음부터 투약량 이전까지
                            성분명 = ' '.join(parts[2:-5])
                        else:
                            # 성분코드가 없는 경우 (최소 7개)
                            성분코드 = ''
                            일수 = int(parts[-1])
                            횟수 = parts[-2]
                            함량 = parts[-3]
                            투약량 = parts[-4]
                            # 성분명: 약품명(parts[1]) 다음부터 투약량 이전까지
                            성분명 = ' '.join(parts[2:-4])
                        
                        drug_info = {
                            '조제일자': current_date,
                            '약품코드': parts[0],
                            '약품명': parts[1],
                            '성분명': 성분명,
                            '투약량': 투약량,
                            '함량': 함량,
                            '횟수': 횟수,
                            '일수': 일수,
                            '성분코드': 성분코드
                        }
                        self.raw_data.append(drug_info)
            except (ValueError, IndexError):
                # 파싱 실패한 라인은 건너뛰기
                continue
        
        return len(self.raw_data)
    
    def group_by_drug(self):
        """약품명을 기준으로 그룹핑"""
        self.grouped_drugs = defaultdict(list)
        
        for drug in self.raw_data:
            # 약품명과 함량을 키로 사용
            key = f"{drug['약품명']}_{drug['함량']}"
            self.grouped_drugs[key].append(drug)
        
        return self.grouped_drugs
    
    def get_long_term_drugs(self, min_days=30):
        """장기간 복용중인 약물 필터링 (총 조제일수 30일 이상)"""
        if not self.grouped_drugs:
            self.group_by_drug()
        
        long_term_drugs = []
        today = datetime.now()
        
        for drug_key, prescriptions in self.grouped_drugs.items():
            # 총 조제일수 계산
            total_days = sum(p['일수'] for p in prescriptions)
            
            # 30일 이상인 약물만 선택
            if total_days >= min_days:
                # 가장 최근 조제 내역 찾기
                latest = max(prescriptions, key=lambda x: x['조제일자'])
                
                # 남은 일수 계산: 최근조제일자 + 일수 - 오늘날짜
                end_date = latest['조제일자'] + timedelta(days=latest['일수'])
                remaining_days = (end_date - today).days
                
                # 처방 기간 계산 (첫 처방일 ~ 마지막 처방일)
                first_date = min(prescriptions, key=lambda x: x['조제일자'])['조제일자']
                last_date = max(prescriptions, key=lambda x: x['조제일자'])['조제일자']
                period_days = (last_date - first_date).days
                period = f"{first_date.strftime('%Y-%m-%d')} ~ {last_date.strftime('%Y-%m-%d')} ({period_days}일)"
                
                drug_summary = {
                    '약품명': latest['약품명'],
                    '성분명': latest['성분명'],
                    '남은일수': remaining_days,
                    '총조제일수': total_days,
                    '투약량': latest['투약량'],
                    '함량': latest['함량'],
                    '횟수': latest['횟수'],
                    '처방기간': period,
                    '최근조제일': latest['조제일자'].strftime('%Y-%m-%d'),
                    '조제횟수': len(prescriptions)
                }
                long_term_drugs.append(drug_summary)
        
        # 남은 일수 기준 오름차순 정렬 (소진된 약이 위로)
        long_term_drugs.sort(key=lambda x: x['남은일수'])
        
        return long_term_drugs
    
    def get_recent_drugs(self, days=90):
        """최근 N일 이내 처방받은 약물 (중복 제거)"""
        today = datetime.now()
        cutoff_date = today - timedelta(days=days)
        
        recent_drugs = {}
        
        for drug in self.raw_data:
            # 최근 90일 이내 처방만 선택
            if drug['조제일자'] >= cutoff_date:
                key = f"{drug['약품명']}_{drug['함량']}"
                
                # 이미 있으면 최신 것으로 업데이트
                if key not in recent_drugs or drug['조제일자'] > recent_drugs[key]['조제일자']:
                    recent_drugs[key] = {
                        '약품명': drug['약품명'],
                        '성분명': drug['성분명'],
                        '투약량': drug['투약량'],
                        '함량': drug['함량'],
                        '횟수': drug['횟수'],
                        '일수': drug['일수'],
                        '조제일자': drug['조제일자']
                    }
        
        # 리스트로 변환하고 조제일자 기준 내림차순 정렬
        result = []
        for drug_data in recent_drugs.values():
            result.append({
                '약품명': drug_data['약품명'],
                '성분명': drug_data['성분명'],
                '투약량': drug_data['투약량'],
                '함량': drug_data['함량'],
                '횟수': drug_data['횟수'],
                '일수': drug_data['일수'],
                '조제일자': drug_data['조제일자'].strftime('%Y-%m-%d')
            })
        
        result.sort(key=lambda x: x['조제일자'], reverse=True)
        
        return result


class GeminiDrugInfo:
    """Gemini API를 사용한 약물 정보 조회 클래스"""
    
    def __init__(self):
        """Gemini API 초기화"""
        # 환경변수 로드
        load_dotenv()
        api_key = os.getenv('GEMINI_API_KEY')
        
        if not api_key:
            raise ValueError("GEMINI_API_KEY가 .env 파일에 설정되지 않았습니다.")
        
        # Gemini API 클라이언트 생성
        os.environ['GOOGLE_API_KEY'] = api_key
        self.client = genai.Client(api_key=api_key)
    
    def get_drug_efficacy(self, drug_name, ingredient_name, content):
        """약물의 효능/효과를 XML 형식으로 가져오기
        
        Args:
            drug_name: 약품명
            ingredient_name: 성분명
            content: 함량
            
        Returns:
            dict: {'efficacy_xml': XML 문자열, 'error': 에러 메시지}
        """
        result = {
            'efficacy_xml': '',
            'error': None
        }
        
        try:
            # 프롬프트 생성
            prompt = f"""약품명: {drug_name}
성분명: {ingredient_name}
함량: {content}

위 약물의 효능/효과를 정확하게 조사하여 아래 XML 형식으로 작성해주세요.
각 효능/효과는 번호를 포함하여 ARTICLE 태그의 title 속성에 작성합니다.

<DOC title="효능효과" type="EE">
<SECTION title="">
<ARTICLE title="1. 첫 번째 효능효과"/>
<ARTICLE title="2. 두 번째 효능효과"/>
<ARTICLE title="3. 세 번째 효능효과"/>
</SECTION>
</DOC>

주의사항:
1. 실제 의약품 정보를 기반으로 정확하게 작성해주세요.
2. 효능효과가 하나만 있어도 괜찮습니다.
3. XML 형식을 정확히 지켜주세요.
4. ARTICLE 태그는 자체 닫는 태그로 작성해주세요 (/>).
5. 다른 설명 없이 XML만 출력해주세요."""

            # Gemini API 호출
            response = self.client.models.generate_content(
                model="gemini-2.5-flash-lite",
                contents=prompt
            )
            
            if response and response.text:
                xml_text = response.text.strip()
                
                # XML 태그만 추출 (코드 블록이나 다른 텍스트 제거)
                if '```' in xml_text:
                    # 코드 블록에서 추출
                    xml_match = re.search(r'```(?:xml)?\s*(.*?)\s*```', xml_text, re.DOTALL)
                    if xml_match:
                        xml_text = xml_match.group(1).strip()
                
                # XML 유효성 검증
                try:
                    ET.fromstring(xml_text)
                    result['efficacy_xml'] = xml_text
                except ET.ParseError:
                    result['error'] = 'XML 형식 파싱 오류가 발생했습니다.'
                    result['efficacy_xml'] = xml_text  # 원본도 함께 반환
            else:
                result['error'] = 'API 응답이 비어있습니다.'
                
        except Exception as e:
            result['error'] = f'Gemini API 호출 오류: {str(e)}'
        
        return result
    
    def parse_efficacy_xml(self, xml_text):
        """효능/효과 XML을 파싱하여 보기 좋은 텍스트로 변환
        
        Args:
            xml_text: XML 문자열
            
        Returns:
            str: 포맷된 텍스트
        """
        try:
            root = ET.fromstring(xml_text)
            
            result_text = ""
            
            # DOC 제목
            doc_title = root.get('title', '효능효과')
            result_text += f"[{doc_title}]\n\n"
            
            # SECTION 내의 ARTICLE들 추출
            for section in root.findall('.//SECTION'):
                for article in section.findall('ARTICLE'):
                    title = article.get('title', '')
                    if title:
                        result_text += f"{title}\n"
            
            return result_text.strip()
            
        except ET.ParseError as e:
            return f"XML 파싱 오류: {str(e)}\n\n원본:\n{xml_text}"
        except Exception as e:
            return f"오류 발생: {str(e)}\n\n원본:\n{xml_text}"


class DrugManagerGUI:
    """약물 관리 GUI 클래스"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("💊 약물 정보 관리 시스템")
        self.root.geometry("1500x900")
        
        self.parser = DrugParser()
        
        # Gemini API 인스턴스 (에러 시 None)
        try:
            self.gemini_api = GeminiDrugInfo()
        except Exception as e:
            self.gemini_api = None
            print(f"Gemini API 초기화 실패: {e}")
        
        # 제외할 약품 목록: [{"keyword": "...", "약품명": T/F, "성분명": T/F, "성분코드": T/F}]
        self.excluded_drugs = []
        self.settings_file = "drug_settings.json"
        
        # 폰트 크기 및 테마 설정
        self.font_size = 13
        self.theme_mode = "dark"  # "dark" or "light"
        
        self.load_settings()
        self.set_theme_colors()
        self.setup_ui()
    
    def toggle_theme(self):
        """테마 전환"""
        self.theme_mode = "light" if self.theme_mode == "dark" else "dark"
        ctk.set_appearance_mode(self.theme_mode)
        bg_color = "#0d0d0d" if self.theme_mode == "dark" else "#f5f5f5"
        self.root.configure(fg_color=bg_color)
        self.set_theme_colors()
        self.setup_ui()
        self.save_settings()
    
    def set_theme_colors(self):
        """테마에 따라 색상 팔레트 설정"""
        if self.theme_mode == "dark":
            # 부드러운 다크 테마
            self.colors = {
                'primary': '#303030',
                'primary_hover': '#404040',
                'success': '#303030',
                'success_hover': '#404040',
                'warning': '#303030',
                'danger': '#303030',
                'danger_hover': '#404040',
                'secondary': '#303030',
                'secondary_hover': '#404040',
                'background': '#0d0d0d',
                'card_bg': '#1a1a1a',
                'text': '#cccccc',
                'text_secondary': '#808080',
                # 스크롤바 색상
                'scrollbar_bg': '#1a1a1a',
                'scrollbar_trough': '#0d0d0d',
                'scrollbar_arrow': '#4a4a4a',
                # 테이블 색상
                'table_bg': '#1a1a1a',
                'table_fg': '#cccccc',
                'table_header_bg': '#222222',
                'table_header_fg': '#aaaaaa',
                'table_select_bg': '#2a2a2a',
                'table_select_fg': '#e0e0e0',
                # 설정 모달 배경
                'modal_bg': '#1a1a1a'
            }
        else:  # light
            # 깔끔한 라이트 테마
            self.colors = {
                'primary': '#e8e8e8',        # 밝은 회색 버튼
                'primary_hover': '#d8d8d8',
                'success': '#e8e8e8',
                'success_hover': '#d8d8d8',
                'warning': '#e8e8e8',
                'danger': '#e8e8e8',
                'danger_hover': '#d8d8d8',
                'secondary': '#e8e8e8',
                'secondary_hover': '#d8d8d8',
                'background': '#f5f5f5',
                'card_bg': '#ffffff',
                'text': '#1a1a1a',
                'text_secondary': '#666666',
                # 스크롤바 색상
                'scrollbar_bg': '#d0d0d0',
                'scrollbar_trough': '#f5f5f5',
                'scrollbar_arrow': '#808080',
                # 테이블 색상
                'table_bg': '#ffffff',
                'table_fg': '#1a1a1a',
                'table_header_bg': '#e0e0e0',
                'table_header_fg': '#333333',
                'table_select_bg': '#d0d0d0',
                'table_select_fg': '#000000',
                # 설정 모달 배경
                'modal_bg': '#1a1a1a'
            }
    
    def setup_ui(self):
        """GUI 구성 요소 설정"""
        # 윈도우 크기 조정 설정
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(0, weight=1)
        
        # 메인 프레임 (배경)
        main_frame = ctk.CTkFrame(self.root, corner_radius=0, fg_color=self.colors['background'])
        main_frame.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        main_frame.grid_columnconfigure(0, weight=1)
        main_frame.grid_columnconfigure(1, weight=2)
        main_frame.grid_rowconfigure(0, weight=1)
        
        # ===== 왼쪽 영역: 입력 =====
        left_frame = ctk.CTkFrame(main_frame, corner_radius=0, fg_color=self.colors['card_bg'])
        left_frame.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=10)
        left_frame.grid_columnconfigure(0, weight=1)
        left_frame.grid_rowconfigure(1, weight=1)
        
        # 입력 영역 레이블
        input_label = ctk.CTkLabel(
            left_frame,
            text="입력",
            font=ctk.CTkFont(family="맑은 고딕", size=15),
            anchor="w",
            text_color=self.colors['text_secondary']
        )
        input_label.grid(row=0, column=0, sticky="w", padx=10, pady=(10, 5))
        
        # 텍스트 입력 영역
        self.input_text = ctk.CTkTextbox(
            left_frame,
            font=ctk.CTkFont(family="맑은 고딕", size=14),
            wrap="none",
            border_width=0,
            corner_radius=0,
            fg_color=self.colors['card_bg'],
            text_color=self.colors['text']
        )
        self.input_text.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        
        # 버튼 프레임
        button_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        button_frame.grid(row=2, column=0, pady=(0, 10))
        
        # 버튼 텍스트 색상 (테마별)
        button_text_color = "#ffffff" if self.theme_mode == "dark" else "#000000"
        
        # 분석 버튼
        analyze_button = ctk.CTkButton(
            button_frame,
            text="분석",
            command=self.analyze_data,
            width=80,
            height=40,
            font=ctk.CTkFont(family="맑은 고딕", size=14, weight="bold"),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        analyze_button.pack(side="left", padx=3)
        
        # 설정 버튼
        settings_button = ctk.CTkButton(
            button_frame,
            text="설정",
            command=self.open_settings,
            width=80,
            height=40,
            font=ctk.CTkFont(family="맑은 고딕", size=14, weight="bold"),
            corner_radius=0,
            fg_color=self.colors['secondary'],
            hover_color=self.colors['secondary_hover'],
            text_color=button_text_color
        )
        settings_button.pack(side="left", padx=3)
        
        # ===== 오른쪽 영역: 결과 =====
        right_frame = ctk.CTkFrame(main_frame, corner_radius=0, fg_color=self.colors['card_bg'])
        right_frame.grid(row=0, column=1, sticky="nsew", padx=(5, 10), pady=10)
        right_frame.grid_columnconfigure(0, weight=1)
        right_frame.grid_rowconfigure(1, weight=1)
        right_frame.grid_rowconfigure(3, weight=1)
        
        # 장기 복용 약물 헤더 프레임
        long_term_header = ctk.CTkFrame(right_frame, fg_color="transparent")
        long_term_header.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        long_term_header.grid_columnconfigure(0, weight=1)
        
        # 장기 복용 약물 레이블
        long_term_label = ctk.CTkLabel(
            long_term_header,
            text="장기 복용",
            font=ctk.CTkFont(family="맑은 고딕", size=15),
            anchor="w",
            text_color=self.colors['text_secondary']
        )
        long_term_label.pack(side="left")
        
        # Export 버튼
        export_long_btn = ctk.CTkButton(
            long_term_header,
            text="Export",
            command=lambda: self.export_table_data(self.long_term_tree, "장기 복용 약물"),
            width=80,
            height=28,
            font=ctk.CTkFont(family="맑은 고딕", size=12),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        export_long_btn.pack(side="right")
        
        # 장기 복용 약물 트리뷰 컨테이너
        long_term_container = tk.Frame(right_frame, bg=self.colors['background'])
        long_term_container.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        long_term_container.grid_columnconfigure(0, weight=1)
        long_term_container.grid_rowconfigure(0, weight=1)
        
        # 스타일 설정
        style = ttk.Style()
        style.theme_use('clam')
        
        # 스크롤바 스타일
        style.configure('Vertical.TScrollbar',
                       background=self.colors['scrollbar_bg'],
                       troughcolor=self.colors['scrollbar_trough'],
                       borderwidth=0,
                       arrowcolor=self.colors['scrollbar_arrow'])
        style.configure('Horizontal.TScrollbar',
                       background=self.colors['scrollbar_bg'],
                       troughcolor=self.colors['scrollbar_trough'],
                       borderwidth=0,
                       arrowcolor=self.colors['scrollbar_arrow'])
        style.map('Vertical.TScrollbar',
                 background=[('active', self.colors['primary']), ('pressed', self.colors['primary_hover'])])
        style.map('Horizontal.TScrollbar',
                 background=[('active', self.colors['primary']), ('pressed', self.colors['primary_hover'])])
        
        # Treeview 스타일
        rowheight = int(self.font_size * 2.8)
        style.configure('Custom.Treeview',
                       background=self.colors['table_bg'],
                       foreground=self.colors['table_fg'],
                       fieldbackground=self.colors['table_bg'],
                       borderwidth=0,
                       rowheight=rowheight,
                       font=('맑은 고딕', self.font_size))
        style.configure('Custom.Treeview.Heading',
                       background=self.colors['table_header_bg'],
                       foreground=self.colors['table_header_fg'],
                       borderwidth=0,
                       relief='flat',
                       font=('맑은 고딕', self.font_size, 'bold'))
        style.map('Custom.Treeview',
                 background=[('selected', self.colors['table_select_bg'])],
                 foreground=[('selected', self.colors['table_select_fg'])])
        style.map('Custom.Treeview.Heading',
                 background=[('active', self.colors['primary'])])
        
        # 장기 복용 약물 트리뷰 생성
        long_columns = ('약품명', '성분명', '남은일수', '총조제일수', '처방기간', '투약량', '함량', '횟수')
        self.long_term_tree = ttk.Treeview(long_term_container, columns=long_columns, show='headings', 
                                          height=12, style='Custom.Treeview', selectmode='extended')
        
        # 컬럼 헤더 설정
        long_widths = {
            '약품명': 200,
            '성분명': 150,
            '남은일수': 80,
            '총조제일수': 90,
            '처방기간': 200,
            '투약량': 70,
            '함량': 90,
            '횟수': 60
        }
        
        for col in long_columns:
            self.long_term_tree.heading(col, text=col)
            self.long_term_tree.column(col, width=long_widths.get(col, 100), anchor='center')
        
        # 약품명은 왼쪽 정렬
        self.long_term_tree.column('약품명', anchor='w')
        self.long_term_tree.column('성분명', anchor='w')
        
        # 스크롤바
        v_scrollbar1 = ttk.Scrollbar(long_term_container, orient="vertical", command=self.long_term_tree.yview)
        h_scrollbar1 = ttk.Scrollbar(long_term_container, orient="horizontal", command=self.long_term_tree.xview)
        self.long_term_tree.configure(yscrollcommand=v_scrollbar1.set, xscrollcommand=h_scrollbar1.set)
        
        # 그리드 배치
        self.long_term_tree.grid(row=0, column=0, sticky="nsew")
        v_scrollbar1.grid(row=0, column=1, sticky="ns")
        h_scrollbar1.grid(row=1, column=0, sticky="ew")
        
        # 복사 기능 추가 (장기 복용)
        def copy_long_term_selection(event=None):
            """선택된 행을 클립보드에 복사"""
            selection = self.long_term_tree.selection()
            if not selection:
                return
            
            # 헤더 추가
            headers = ['약품명', '성분명', '남은일수', '총조제일수', '처방기간', '투약량', '함량', '횟수']
            copied_data = '\t'.join(headers) + '\n'
            
            # 선택된 행들의 데이터 추가
            for item in selection:
                values = self.long_term_tree.item(item)['values']
                copied_data += '\t'.join(str(v) for v in values) + '\n'
            
            # 클립보드에 복사
            self.root.clipboard_clear()
            self.root.clipboard_append(copied_data.strip())
        
        # Ctrl+C 바인딩
        self.long_term_tree.bind('<Control-c>', copy_long_term_selection)
        self.long_term_tree.bind('<Control-C>', copy_long_term_selection)
        
        # 상세정보 보기 함수
        def show_long_term_details():
            """선택된 약물의 상세정보 표시"""
            selection = self.long_term_tree.selection()
            if not selection:
                messagebox.showwarning("경고", "약물을 선택해주세요.")
                return
            
            # 첫 번째 선택 항목의 데이터 가져오기
            item = selection[0]
            values = self.long_term_tree.item(item)['values']
            drug_name = values[0]  # 약품명
            
            # 상세정보 창 표시
            self.show_drug_details(drug_name, from_table='long_term')
        
        # 우클릭 메뉴
        long_term_menu = tk.Menu(self.long_term_tree, tearoff=0, bg=self.colors['card_bg'], fg=self.colors['text'])
        long_term_menu.add_command(label="상세정보 보기", command=show_long_term_details)
        long_term_menu.add_separator()
        long_term_menu.add_command(label="복사 (Ctrl+C)", command=copy_long_term_selection)
        
        def show_long_term_menu(event):
            long_term_menu.post(event.x_root, event.y_root)
        
        self.long_term_tree.bind('<Button-3>', show_long_term_menu)
        
        # 90일 이내 처방 약물 헤더 프레임
        recent_header = ctk.CTkFrame(right_frame, fg_color="transparent")
        recent_header.grid(row=2, column=0, sticky="ew", padx=10, pady=(10, 5))
        recent_header.grid_columnconfigure(0, weight=1)
        
        # 90일 이내 처방 약물 레이블
        recent_label = ctk.CTkLabel(
            recent_header,
            text="최근 처방",
            font=ctk.CTkFont(family="맑은 고딕", size=15),
            anchor="w",
            text_color=self.colors['text_secondary']
        )
        recent_label.pack(side="left")
        
        # Export 버튼
        export_recent_btn = ctk.CTkButton(
            recent_header,
            text="Export",
            command=lambda: self.export_table_data(self.recent_tree, "최근 처방 약물"),
            width=80,
            height=28,
            font=ctk.CTkFont(family="맑은 고딕", size=12),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        export_recent_btn.pack(side="right")
        
        # 90일 이내 처방 약물 트리뷰 컨테이너
        recent_container = tk.Frame(right_frame, bg=self.colors['background'])
        recent_container.grid(row=3, column=0, sticky="nsew", padx=10, pady=(0, 10))
        recent_container.grid_columnconfigure(0, weight=1)
        recent_container.grid_rowconfigure(0, weight=1)
        
        # 90일 이내 처방 약물 트리뷰 생성
        recent_columns = ('약품명', '성분명', '투약량', '함량', '횟수', '일수', '조제일자')
        self.recent_tree = ttk.Treeview(recent_container, columns=recent_columns, show='headings', 
                                       height=12, style='Custom.Treeview', selectmode='extended')
        
        # 컬럼 헤더 설정
        recent_widths = {
            '약품명': 200,
            '성분명': 150,
            '투약량': 70,
            '함량': 90,
            '횟수': 60,
            '일수': 60,
            '조제일자': 100
        }
        
        for col in recent_columns:
            self.recent_tree.heading(col, text=col)
            self.recent_tree.column(col, width=recent_widths.get(col, 100), anchor='center')
        
        # 약품명은 왼쪽 정렬
        self.recent_tree.column('약품명', anchor='w')
        self.recent_tree.column('성분명', anchor='w')
        
        # 스크롤바
        v_scrollbar2 = ttk.Scrollbar(recent_container, orient="vertical", command=self.recent_tree.yview)
        h_scrollbar2 = ttk.Scrollbar(recent_container, orient="horizontal", command=self.recent_tree.xview)
        self.recent_tree.configure(yscrollcommand=v_scrollbar2.set, xscrollcommand=h_scrollbar2.set)
        
        # 그리드 배치
        self.recent_tree.grid(row=0, column=0, sticky="nsew")
        v_scrollbar2.grid(row=0, column=1, sticky="ns")
        h_scrollbar2.grid(row=1, column=0, sticky="ew")
        
        # 복사 기능 추가 (최근 처방)
        def copy_recent_selection(event=None):
            """선택된 행을 클립보드에 복사"""
            selection = self.recent_tree.selection()
            if not selection:
                return
            
            # 헤더 추가
            headers = ['약품명', '성분명', '투약량', '함량', '횟수', '일수', '조제일자']
            copied_data = '\t'.join(headers) + '\n'
            
            # 선택된 행들의 데이터 추가
            for item in selection:
                values = self.recent_tree.item(item)['values']
                copied_data += '\t'.join(str(v) for v in values) + '\n'
            
            # 클립보드에 복사
            self.root.clipboard_clear()
            self.root.clipboard_append(copied_data.strip())
        
        # Ctrl+C 바인딩
        self.recent_tree.bind('<Control-c>', copy_recent_selection)
        self.recent_tree.bind('<Control-C>', copy_recent_selection)
        
        # 상세정보 보기 함수
        def show_recent_details():
            """선택된 약물의 상세정보 표시"""
            selection = self.recent_tree.selection()
            if not selection:
                messagebox.showwarning("경고", "약물을 선택해주세요.")
                return
            
            # 첫 번째 선택 항목의 데이터 가져오기
            item = selection[0]
            values = self.recent_tree.item(item)['values']
            drug_name = values[0]  # 약품명
            
            # 상세정보 창 표시
            self.show_drug_details(drug_name, from_table='recent')
        
        # 우클릭 메뉴
        recent_menu = tk.Menu(self.recent_tree, tearoff=0, bg=self.colors['card_bg'], fg=self.colors['text'])
        recent_menu.add_command(label="상세정보 보기", command=show_recent_details)
        recent_menu.add_separator()
        recent_menu.add_command(label="복사 (Ctrl+C)", command=copy_recent_selection)
        
        def show_recent_menu(event):
            recent_menu.post(event.x_root, event.y_root)
        
        self.recent_tree.bind('<Button-3>', show_recent_menu)
    
    def analyze_data(self):
        """데이터 분석 실행"""
        # 입력 텍스트 가져오기
        text = self.input_text.get("1.0", "end")
        
        if not text.strip():
            messagebox.showwarning("경고", "분석할 데이터를 입력해주세요.")
            return
        
        try:
            # 데이터 파싱
            count = self.parser.parse_text(text)
            
            if count == 0:
                messagebox.showwarning("경고", "유효한 데이터가 없습니다.\n데이터 형식을 확인해주세요.")
                return
            
            # 장기 복용 약물 추출
            long_term_drugs = self.parser.get_long_term_drugs(min_days=30)
            
            # 제외 리스트 적용 (부분 매칭)
            long_term_drugs = [drug for drug in long_term_drugs 
                              if not any((excluded['약품명'] and excluded['keyword'] in drug['약품명']) or
                                        (excluded['성분명'] and excluded['keyword'] in drug['성분명']) or
                                        (excluded['성분코드'] and excluded['keyword'] in drug['성분코드'])
                                        for excluded in self.excluded_drugs)]
            
            # 90일 이내 처방 약물 추출
            recent_drugs = self.parser.get_recent_drugs(days=90)
            
            # 제외 리스트 적용 (부분 매칭)
            recent_drugs = [drug for drug in recent_drugs 
                           if not any((excluded['약품명'] and excluded['keyword'] in drug['약품명']) or
                                     (excluded['성분명'] and excluded['keyword'] in drug['성분명']) or
                                     (excluded['성분코드'] and excluded['keyword'] in drug['성분코드'])
                                     for excluded in self.excluded_drugs)]
            
            # 장기 복용 약물 목록 (중복 제거용)
            long_term_keys = set([f"{drug['약품명']}_{drug['함량']}" for drug in long_term_drugs])
            
            # 90일 이내 처방 약물에서 장기 복용 약물 제외
            recent_drugs_filtered = [drug for drug in recent_drugs 
                                    if f"{drug['약품명']}_{drug['함량']}" not in long_term_keys]
            
            # 기존 테이블 내용 삭제
            for item in self.long_term_tree.get_children():
                self.long_term_tree.delete(item)
            for item in self.recent_tree.get_children():
                self.recent_tree.delete(item)
            
            # 장기 복용 약물 표시
            for drug in long_term_drugs:
                values = (
                    drug['약품명'],
                    drug['성분명'],
                    f"{drug['남은일수']}일",
                    f"{drug['총조제일수']}일",
                    drug['처방기간'],
                    drug['투약량'],
                    drug['함량'],
                    drug['횟수']
                )
                self.long_term_tree.insert('', 'end', values=values)
            
            # 90일 이내 처방 약물 표시
            for drug in recent_drugs_filtered:
                values = (
                    drug['약품명'],
                    drug['성분명'],
                    drug['투약량'],
                    drug['함량'],
                    drug['횟수'],
                    f"{drug['일수']}일",
                    drug['조제일자']
                )
                self.recent_tree.insert('', 'end', values=values)
            
        except Exception as e:
            messagebox.showerror("오류", f"데이터 분석 중 오류가 발생했습니다:\n{str(e)}")
    
    def clear_all(self):
        """모든 데이터 초기화"""
        self.input_text.delete("1.0", "end")
        for item in self.long_term_tree.get_children():
            self.long_term_tree.delete(item)
        for item in self.recent_tree.get_children():
            self.recent_tree.delete(item)
    
    def load_settings(self):
        """설정 파일에서 제외 약품 목록, 폰트 크기, 테마 로드"""
        try:
            if os.path.exists(self.settings_file):
                with open(self.settings_file, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                    self.excluded_drugs = settings.get('excluded_drugs', [])
                    self.font_size = settings.get('font_size', 13)
                    self.theme_mode = settings.get('theme_mode', 'dark')
                    # 호환성: 이전 형식 변환
                    converted = []
                    for item in self.excluded_drugs:
                        if isinstance(item, dict) and 'keyword' in item:
                            if 'type' in item:  # 이전 형식
                                converted.append({
                                    'keyword': item['keyword'],
                                    '약품명': item['type'] == '약품명',
                                    '성분명': item['type'] == '성분명',
                                    '성분코드': False
                                })
                            else:  # 새 형식
                                converted.append(item)
                    self.excluded_drugs = converted
        except Exception as e:
            print(f"설정 로드 오류: {e}")
            self.excluded_drugs = []
            self.font_size = 13
            self.theme_mode = 'dark'
    
    def save_settings(self):
        """설정을 파일에 저장"""
        try:
            settings = {
                'excluded_drugs': self.excluded_drugs,
                'font_size': self.font_size,
                'theme_mode': self.theme_mode
            }
            with open(self.settings_file, 'w', encoding='utf-8') as f:
                json.dump(settings, f, ensure_ascii=False, indent=2)
        except Exception as e:
            messagebox.showerror("오류", f"설정 저장 중 오류가 발생했습니다:\n{str(e)}")
    
    def export_table_data(self, tree, title):
        """테이블 데이터를 텍스트로 내보내기"""
        # 데이터가 없으면 리턴
        if not tree.get_children():
            messagebox.showwarning("경고", "내보낼 데이터가 없습니다.")
            return
        
        # Export 창 생성
        export_window = ctk.CTkToplevel(self.root)
        export_window.title(f"{title} - Export")
        export_window.geometry("900x700")
        export_window.transient(self.root)
        export_window.configure(fg_color=self.colors['card_bg'])
        
        # 제목 레이블
        title_label = ctk.CTkLabel(
            export_window,
            text=title,
            font=ctk.CTkFont(family="맑은 고딕", size=16, weight="bold"),
            text_color=self.colors['text']
        )
        title_label.pack(pady=(15, 10))
        
        # 컬럼 선택 프레임
        column_frame = ctk.CTkFrame(export_window, fg_color=self.colors['background'], corner_radius=0)
        column_frame.pack(fill="x", padx=15, pady=(0, 10))
        
        # 컬럼 선택 제목
        column_title = ctk.CTkLabel(
            column_frame,
            text="📋 내보낼 컬럼 선택",
            font=ctk.CTkFont(family="맑은 고딕", size=14, weight="bold"),
            text_color=self.colors['text']
        )
        column_title.pack(pady=(10, 5))
        
        # 테이블 컬럼 가져오기
        columns = tree['columns']
        
        # 체크박스 프레임
        checkbox_frame = ctk.CTkFrame(column_frame, fg_color="transparent")
        checkbox_frame.pack(pady=(5, 10))
        
        # 각 컬럼별 체크박스 변수
        column_vars = {}
        radio_fg = self.colors['primary']
        radio_hover = self.colors['primary_hover']
        checkmark_color = "#000000" if self.theme_mode == "light" else "#ffffff"
        
        for i, col in enumerate(columns):
            var = tk.BooleanVar(value=True)
            column_vars[col] = var
            
            checkbox = ctk.CTkCheckBox(
                checkbox_frame,
                text=col,
                variable=var,
                font=ctk.CTkFont(family="맑은 고딕", size=13),
                text_color=self.colors['text'],
                fg_color=radio_fg,
                hover_color=radio_hover,
                checkmark_color=checkmark_color,
                checkbox_width=22,
                checkbox_height=22,
                corner_radius=0,
                command=lambda: update_preview()
            )
            checkbox.grid(row=i // 4, column=i % 4, padx=10, pady=5, sticky="w")
        
        # 전체 선택/해제 버튼
        button_text_color = "#ffffff" if self.theme_mode == "dark" else "#000000"
        
        select_button_frame = ctk.CTkFrame(column_frame, fg_color="transparent")
        select_button_frame.pack(pady=(0, 10))
        
        def select_all_columns():
            for var in column_vars.values():
                var.set(True)
            update_preview()
        
        def deselect_all_columns():
            for var in column_vars.values():
                var.set(False)
            update_preview()
        
        select_all_btn = ctk.CTkButton(
            select_button_frame,
            text="전체 선택",
            command=select_all_columns,
            width=100,
            height=30,
            font=ctk.CTkFont(family="맑은 고딕", size=12),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        select_all_btn.pack(side="left", padx=5)
        
        deselect_all_btn = ctk.CTkButton(
            select_button_frame,
            text="전체 해제",
            command=deselect_all_columns,
            width=100,
            height=30,
            font=ctk.CTkFont(family="맑은 고딕", size=12),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        deselect_all_btn.pack(side="left", padx=5)
        
        # 텍스트박스 프레임
        text_frame = ctk.CTkFrame(export_window, fg_color="transparent")
        text_frame.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        
        # 텍스트박스 생성 (드래그 선택 가능)
        text_box = ctk.CTkTextbox(
            text_frame,
            font=ctk.CTkFont(family="맑은 고딕", size=self.font_size),
            fg_color=self.colors['background'],
            text_color=self.colors['text'],
            corner_radius=0,
            wrap="none"
        )
        text_box.pack(fill="both", expand=True)
        
        # 미리보기 업데이트 함수
        def update_preview():
            # 선택된 컬럼 필터링
            selected_columns = [col for col in columns if column_vars[col].get()]
            
            if not selected_columns:
                text_box.delete("1.0", "end")
                text_box.insert("1.0", "⚠️ 최소 하나 이상의 컬럼을 선택해주세요.")
                return
            
            # 컬럼 인덱스 매핑
            selected_indices = [i for i, col in enumerate(columns) if column_vars[col].get()]
            
            # 텍스트박스 초기화
            text_box.delete("1.0", "end")
            
            # 헤더 추가
            header = '\t'.join(selected_columns)
            text_box.insert("1.0", header + '\n')
            text_box.insert("end", '=' * 100 + '\n')
            
            # 데이터 행 추가
            for item in tree.get_children():
                values = tree.item(item)['values']
                selected_values = [str(values[i]) for i in selected_indices]
                row = '\t'.join(selected_values)
                text_box.insert("end", row + '\n')
        
        # 초기 미리보기
        update_preview()
        
        # 버튼 프레임
        button_frame = ctk.CTkFrame(export_window, fg_color="transparent")
        button_frame.pack(pady=(0, 15))
        
        # 전체 선택 버튼
        def select_all_text():
            text_box.tag_add("sel", "1.0", "end")
            text_box.mark_set("insert", "1.0")
            text_box.see("insert")
        
        select_all_btn = ctk.CTkButton(
            button_frame,
            text="전체 선택",
            command=select_all_text,
            width=120,
            height=36,
            font=ctk.CTkFont(family="맑은 고딕", size=13),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        select_all_btn.pack(side="left", padx=5)
        
        # 복사 버튼
        def copy_all():
            content = text_box.get("1.0", "end-1c")
            if content.strip():
                self.root.clipboard_clear()
                self.root.clipboard_append(content)
                messagebox.showinfo("알림", "클립보드에 복사되었습니다.")
        
        copy_btn = ctk.CTkButton(
            button_frame,
            text="전체 복사",
            command=copy_all,
            width=120,
            height=36,
            font=ctk.CTkFont(family="맑은 고딕", size=13),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        copy_btn.pack(side="left", padx=5)
        
        # 닫기 버튼
        close_btn = ctk.CTkButton(
            button_frame,
            text="닫기",
            command=export_window.destroy,
            width=120,
            height=36,
            font=ctk.CTkFont(family="맑은 고딕", size=13),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        close_btn.pack(side="left", padx=5)
    
    def open_settings(self):
        """설정 창 열기"""
        # 설정 창 생성
        settings_window = ctk.CTkToplevel(self.root)
        settings_window.title("⚙️ 설정")
        settings_window.geometry("750x850")
        settings_window.transient(self.root)
        settings_window.grab_set()
        settings_window.configure(fg_color=self.colors['card_bg'])
        
        # 폰트 크기 설정 프레임
        font_frame = ctk.CTkFrame(settings_window, fg_color="transparent")
        font_frame.pack(fill="x", padx=10, pady=(10, 20))
        
        # 폰트 크기 레이블
        font_label = ctk.CTkLabel(
            font_frame,
            text="테이블 폰트 크기",
            font=ctk.CTkFont(family="맑은 고딕", size=15),
            anchor="w",
            text_color=self.colors['text_secondary']
        )
        font_label.pack(anchor="w", padx=5, pady=(5, 10))
        
        # 폰트 크기 조절 컨트롤 프레임
        control_bg = "#252525" if self.theme_mode == "dark" else "#f0f0f0"
        font_control_frame = ctk.CTkFrame(font_frame, fg_color=control_bg, corner_radius=0)
        font_control_frame.pack(fill="x", padx=5)
        
        # 현재 폰트 크기 표시
        font_size_var = tk.IntVar(value=self.font_size)
        
        font_size_label = ctk.CTkLabel(
            font_control_frame,
            text=f"{self.font_size}",
            font=ctk.CTkFont(family="맑은 고딕", size=20, weight="bold"),
            text_color=self.colors['text']
        )
        font_size_label.pack(side="left", padx=20, pady=15)
        
        # 슬라이더
        def update_font_label(value):
            font_size_label.configure(text=f"{int(float(value))}")
        
        slider_fg = "#333333" if self.theme_mode == "dark" else "#d0d0d0"
        slider_btn = "#cccccc" if self.theme_mode == "dark" else "#666666"
        slider_hover = "#aaaaaa" if self.theme_mode == "dark" else "#444444"
        
        font_slider = ctk.CTkSlider(
            font_control_frame,
            from_=10,
            to=20,
            number_of_steps=10,
            variable=font_size_var,
            command=update_font_label,
            width=400,
            height=20,
            fg_color=slider_fg,
            button_color=slider_btn,
            button_hover_color=slider_hover
        )
        font_slider.pack(side="left", padx=10, pady=15, fill="x", expand=True)
        
        # 테마 설정 프레임
        theme_frame = ctk.CTkFrame(settings_window, fg_color="transparent")
        theme_frame.pack(fill="x", padx=10, pady=(0, 20))
        
        # 테마 레이블
        theme_label = ctk.CTkLabel(
            theme_frame,
            text="테마",
            font=ctk.CTkFont(family="맑은 고딕", size=15),
            anchor="w",
            text_color=self.colors['text_secondary']
        )
        theme_label.pack(anchor="w", padx=5, pady=(5, 10))
        
        # 테마 선택 버튼 프레임
        theme_button_frame = ctk.CTkFrame(theme_frame, fg_color=control_bg, corner_radius=0)
        theme_button_frame.pack(fill="x", padx=5)
        
        # 테마 변수
        theme_var = tk.StringVar(value=self.theme_mode)
        
        radio_fg = "#cccccc" if self.theme_mode == "dark" else "#666666"
        radio_hover = "#aaaaaa" if self.theme_mode == "dark" else "#888888"
        
        # 다크 모드 버튼
        dark_button = ctk.CTkRadioButton(
            theme_button_frame,
            text="다크 모드",
            variable=theme_var,
            value="dark",
            font=ctk.CTkFont(family="맑은 고딕", size=14),
            text_color=self.colors['text'],
            fg_color=radio_fg,
            hover_color=radio_hover
        )
        dark_button.pack(side="left", padx=20, pady=15)
        
        # 라이트 모드 버튼
        light_button = ctk.CTkRadioButton(
            theme_button_frame,
            text="라이트 모드",
            variable=theme_var,
            value="light",
            font=ctk.CTkFont(family="맑은 고딕", size=14),
            text_color=self.colors['text'],
            fg_color=radio_fg,
            hover_color=radio_hover
        )
        light_button.pack(side="left", padx=20, pady=15)
        
        # 리스트 프레임
        list_frame = ctk.CTkFrame(settings_window, fg_color="transparent")
        list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        # 리스트 레이블
        list_label = ctk.CTkLabel(
            list_frame,
            text="제외 약품",
            font=ctk.CTkFont(family="맑은 고딕", size=15),
            anchor="w",
            text_color=self.colors['text_secondary']
        )
        list_label.pack(anchor="w", padx=5, pady=(5, 5))
        
        # Treeview 생성
        tree_frame = tk.Frame(list_frame, bg=self.colors['background'])
        tree_frame.pack(fill="both", expand=True, padx=5, pady=(0, 10))
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)
        
        style = ttk.Style()
        
        # 스크롤바 스타일
        style.configure('Vertical.TScrollbar',
                       background=self.colors['scrollbar_bg'],
                       troughcolor=self.colors['scrollbar_trough'],
                       borderwidth=0,
                       arrowcolor=self.colors['scrollbar_arrow'])
        style.map('Vertical.TScrollbar',
                 background=[('active', self.colors['primary']), ('pressed', self.colors['primary_hover'])])
        
        rowheight_settings = int(self.font_size * 2.8)
        style.configure('Exclusion.Treeview',
                       background=self.colors['table_bg'],
                       foreground=self.colors['table_fg'],
                       fieldbackground=self.colors['table_bg'],
                       rowheight=rowheight_settings,
                       font=('맑은 고딕', self.font_size))
        style.configure('Exclusion.Treeview.Heading',
                       background=self.colors['table_header_bg'],
                       foreground=self.colors['table_header_fg'],
                       font=('맑은 고딕', self.font_size, 'bold'))
        style.map('Exclusion.Treeview',
                 background=[('selected', self.colors['table_select_bg'])],
                 foreground=[('selected', self.colors['table_select_fg'])])
        style.map('Exclusion.Treeview.Heading',
                 background=[('active', self.colors['primary'])])
        
        exclusion_tree = ttk.Treeview(tree_frame, columns=('키워드', '약품명', '성분명', '성분코드'), 
                                     show='headings', height=12, style='Exclusion.Treeview')
        
        exclusion_tree.heading('키워드', text='키워드')
        exclusion_tree.heading('약품명', text='약품명')
        exclusion_tree.heading('성분명', text='성분명')
        exclusion_tree.heading('성분코드', text='성분코드')
        
        exclusion_tree.column('키워드', width=200, anchor='w')
        exclusion_tree.column('약품명', width=100, anchor='center')
        exclusion_tree.column('성분명', width=100, anchor='center')
        exclusion_tree.column('성분코드', width=100, anchor='center')
        
        # 기존 제외 목록 로드
        for item in self.excluded_drugs:
            values = (
                item['keyword'],
                '✓' if item.get('약품명', False) else '',
                '✓' if item.get('성분명', False) else '',
                '✓' if item.get('성분코드', False) else ''
            )
            exclusion_tree.insert('', 'end', values=values)
        
        # 스크롤바
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=exclusion_tree.yview)
        exclusion_tree.configure(yscrollcommand=scrollbar.set)
        
        exclusion_tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        
        # 버튼 프레임
        button_frame = ctk.CTkFrame(settings_window, fg_color="transparent")
        button_frame.pack(pady=20)
        
        def add_exclusion():
            """제외 약품 추가"""
            add_window = ctk.CTkToplevel(settings_window)
            add_window.title("약품 추가")
            add_window.geometry("450x340")
            add_window.transient(settings_window)
            add_window.grab_set()
            add_window.configure(fg_color=self.colors['card_bg'])
            
            # 본문 프레임
            content_frame = ctk.CTkFrame(add_window, fg_color="transparent")
            content_frame.pack(fill="both", expand=True, padx=20, pady=20)
            
            # 키워드 입력
            keyword_label = ctk.CTkLabel(content_frame, text="키워드", 
                                        font=ctk.CTkFont(size=14),
                                        text_color=self.colors['text_secondary'])
            keyword_label.pack(anchor="w", pady=(0, 5))
            keyword_entry = ctk.CTkEntry(content_frame, width=350, height=42, 
                                        font=ctk.CTkFont(size=14),
                                        border_width=0,
                                        corner_radius=0,
                                        fg_color=control_bg,
                                        text_color=self.colors['text'])
            keyword_entry.pack(pady=(0, 20))
            
            # 체크박스 프레임
            check_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
            check_frame.pack(pady=(0, 25))
            
            drug_var = tk.BooleanVar(value=True)
            ingredient_var = tk.BooleanVar(value=False)
            code_var = tk.BooleanVar(value=False)
            
            checkmark_color = "#000000" if self.theme_mode == "light" else "#ffffff"
            
            drug_check = ctk.CTkCheckBox(check_frame, text="약품명", variable=drug_var, 
                                        font=ctk.CTkFont(size=14),
                                        text_color=self.colors['text'],
                                        fg_color=radio_fg,
                                        hover_color=radio_hover,
                                        checkmark_color=checkmark_color,
                                        checkbox_width=24, checkbox_height=24,
                                        corner_radius=0)
            drug_check.pack(side="left", padx=10)
            
            ingredient_check = ctk.CTkCheckBox(check_frame, text="성분명", variable=ingredient_var, 
                                              font=ctk.CTkFont(size=14),
                                              text_color=self.colors['text'],
                                              fg_color=radio_fg,
                                              hover_color=radio_hover,
                                              checkmark_color=checkmark_color,
                                              checkbox_width=24, checkbox_height=24,
                                              corner_radius=0)
            ingredient_check.pack(side="left", padx=10)
            
            code_check = ctk.CTkCheckBox(check_frame, text="성분코드", variable=code_var, 
                                        font=ctk.CTkFont(size=14),
                                        text_color=self.colors['text'],
                                        fg_color=radio_fg,
                                        hover_color=radio_hover,
                                        checkmark_color=checkmark_color,
                                        checkbox_width=24, checkbox_height=24,
                                        corner_radius=0)
            code_check.pack(side="left", padx=10)
            
            # 버튼
            add_btn_frame = ctk.CTkFrame(add_window, fg_color="transparent")
            add_btn_frame.pack(pady=(0, 25))
            
            def confirm_add():
                keyword = keyword_entry.get().strip()
                if not keyword:
                    messagebox.showwarning("경고", "키워드를 입력해주세요.")
                    return
                
                # 리스트에 추가
                self.excluded_drugs.append({
                    'keyword': keyword,
                    '약품명': drug_var.get(),
                    '성분명': ingredient_var.get(),
                    '성분코드': code_var.get()
                })
                
                # Treeview에 추가
                values = (
                    keyword,
                    '✓' if drug_var.get() else '',
                    '✓' if ingredient_var.get() else '',
                    '✓' if code_var.get() else ''
                )
                exclusion_tree.insert('', 'end', values=values)
                
                add_window.destroy()
            
            # 버튼 텍스트 색상 (테마별)
            button_text_color = "#ffffff" if self.theme_mode == "dark" else "#000000"
            
            add_button = ctk.CTkButton(add_btn_frame, text="추가", command=confirm_add, 
                                      width=140, height=42, 
                                      font=ctk.CTkFont(family="맑은 고딕", size=14),
                                      corner_radius=0,
                                      fg_color=self.colors['primary'],
                                      hover_color=self.colors['primary_hover'],
                                      text_color=button_text_color)
            add_button.pack(side="left", padx=5)
            
            cancel_button = ctk.CTkButton(add_btn_frame, text="취소", command=add_window.destroy, 
                                         width=140, height=42,
                                         font=ctk.CTkFont(family="맑은 고딕", size=14),
                                         corner_radius=0,
                                         fg_color=self.colors['primary'], 
                                         hover_color=self.colors['primary_hover'],
                                         text_color=button_text_color)
            cancel_button.pack(side="left", padx=5)
        
        def delete_exclusion():
            """선택된 항목 삭제"""
            selected = exclusion_tree.selection()
            if not selected:
                messagebox.showwarning("경고", "삭제할 항목을 선택해주세요.")
                return
            
            for item in selected:
                index = exclusion_tree.index(item)
                exclusion_tree.delete(item)
                if index < len(self.excluded_drugs):
                    self.excluded_drugs.pop(index)
        
        def save_and_close():
            """설정 저장하고 창 닫기"""
            # 폰트 크기 및 테마 업데이트
            new_font_size = font_size_var.get()
            new_theme = theme_var.get()
            
            ui_changed = False
            
            if new_font_size != self.font_size:
                self.font_size = new_font_size
                ui_changed = True
            
            if new_theme != self.theme_mode:
                self.theme_mode = new_theme
                # 테마 변경 시 색상 팔레트 재설정 및 앱 모드 변경
                ctk.set_appearance_mode(self.theme_mode)
                bg_color = "#0d0d0d" if self.theme_mode == "dark" else "#f5f5f5"
                self.root.configure(fg_color=bg_color)
                self.set_theme_colors()
                ui_changed = True
            
            # UI 변경사항이 있으면 재생성
            if ui_changed:
                self.setup_ui()
            
            self.save_settings()
            settings_window.destroy()
        
        # 버튼 텍스트 색상 (테마별)
        button_text_color = "#ffffff" if self.theme_mode == "dark" else "#000000"
        
        # 추가 버튼
        add_btn = ctk.CTkButton(
            button_frame,
            text="추가",
            command=add_exclusion,
            width=140,
            height=42,
            font=ctk.CTkFont(family="맑은 고딕", size=14),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        add_btn.pack(side="left", padx=5)
        
        # 삭제 버튼
        delete_btn = ctk.CTkButton(
            button_frame,
            text="삭제",
            command=delete_exclusion,
            width=140,
            height=42,
            font=ctk.CTkFont(family="맑은 고딕", size=14),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        delete_btn.pack(side="left", padx=5)
        
        # 저장 버튼
        save_btn = ctk.CTkButton(
            button_frame,
            text="저장",
            command=save_and_close,
            width=140,
            height=42,
            font=ctk.CTkFont(family="맑은 고딕", size=14),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        save_btn.pack(side="left", padx=5)
        
        # 취소 버튼
        cancel_btn = ctk.CTkButton(
            button_frame,
            text="취소",
            command=settings_window.destroy,
            width=140,
            height=42,
            font=ctk.CTkFont(family="맑은 고딕", size=14),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        cancel_btn.pack(side="left", padx=5)
    
    def show_drug_details(self, drug_name, from_table='long_term'):
        """약물 상세정보 창 표시"""
        # 상세정보 창 생성
        detail_window = ctk.CTkToplevel(self.root)
        detail_window.title(f"{drug_name} - 상세정보")
        detail_window.geometry("900x800")
        detail_window.transient(self.root)
        detail_window.configure(fg_color=self.colors['card_bg'])
        
        # 메인 스크롤 프레임
        main_frame = ctk.CTkScrollableFrame(
            detail_window,
            fg_color=self.colors['card_bg'],
            corner_radius=0
        )
        main_frame.pack(fill="both", expand=True, padx=15, pady=15)
        
        # ===== 1. 기본 정보 섹션 =====
        basic_frame = ctk.CTkFrame(main_frame, fg_color=self.colors['background'], corner_radius=0)
        basic_frame.pack(fill="x", pady=(0, 15))
        
        # 제목
        title_label = ctk.CTkLabel(
            basic_frame,
            text="📋 기본 정보",
            font=ctk.CTkFont(family="맑은 고딕", size=16, weight="bold"),
            text_color=self.colors['text'],
            anchor="w"
        )
        title_label.pack(padx=15, pady=(15, 10), anchor="w")
        
        # 약품명으로 원본 데이터 찾기
        drug_data_list = []
        for drug in self.parser.raw_data:
            if drug['약품명'] == drug_name:
                drug_data_list.append(drug)
        
        if drug_data_list:
            latest_drug = drug_data_list[-1]  # 가장 최근 데이터
            
            # 정보 표시
            info_text = f"""약품명: {latest_drug['약품명']}
성분명: {latest_drug['성분명']}
성분코드: {latest_drug['성분코드'] if latest_drug['성분코드'] else '정보 없음'}
함량: {latest_drug['함량']}
투약량: {latest_drug['투약량']}
횟수: {latest_drug['횟수']}"""
            
            info_textbox = ctk.CTkTextbox(
                basic_frame,
                font=ctk.CTkFont(family="맑은 고딕", size=13),
                text_color=self.colors['text'],
                fg_color=self.colors['background'],
                height=120,
                wrap="none"
            )
            info_textbox.pack(padx=15, pady=(0, 15), fill="x")
            info_textbox.insert("1.0", info_text)
            info_textbox.configure(state="disabled")  # 읽기 전용
        
        # ===== 2. 조제 내역 섹션 =====
        history_frame = ctk.CTkFrame(main_frame, fg_color=self.colors['background'], corner_radius=0)
        history_frame.pack(fill="x", pady=(0, 15))
        
        history_title = ctk.CTkLabel(
            history_frame,
            text="📅 조제 내역",
            font=ctk.CTkFont(family="맑은 고딕", size=16, weight="bold"),
            text_color=self.colors['text'],
            anchor="w"
        )
        history_title.pack(padx=15, pady=(15, 10), anchor="w")
        
        # 조제 내역 테이블
        if drug_data_list:
            # 날짜 기준 정렬 (최신순)
            drug_data_list.sort(key=lambda x: x['조제일자'], reverse=True)
            
            history_text = "조제일자          투약량    함량       횟수    일수\n"
            history_text += "=" * 60 + "\n"
            for drug in drug_data_list:
                date_str = drug['조제일자'].strftime('%Y-%m-%d')
                history_text += f"{date_str}    {drug['투약량']:8s}  {drug['함량']:8s}  {drug['횟수']:6s}  {drug['일수']:3d}일\n"
            
            # 통계 정보
            total_count = len(drug_data_list)
            total_days = sum(d['일수'] for d in drug_data_list)
            first_date = min(d['조제일자'] for d in drug_data_list).strftime('%Y-%m-%d')
            last_date = max(d['조제일자'] for d in drug_data_list).strftime('%Y-%m-%d')
            
            history_text += "\n" + "=" * 60 + "\n"
            history_text += f"총 조제 횟수: {total_count}회\n"
            history_text += f"총 조제일수: {total_days}일\n"
            history_text += f"처방 기간: {first_date} ~ {last_date}"
            
            # 텍스트박스로 변경 (드래그 가능하도록)
            history_textbox = ctk.CTkTextbox(
                history_frame,
                font=ctk.CTkFont(family="맑은 고딕", size=12),
                text_color=self.colors['text'],
                fg_color=self.colors['background'],
                height=200,
                wrap="none"
            )
            history_textbox.pack(padx=15, pady=(0, 15), fill="both", expand=True)
            history_textbox.insert("1.0", history_text)
            history_textbox.configure(state="disabled")  # 읽기 전용
        
        # ===== 3. 약물 상세정보 섹션 (Gemini API) =====
        api_frame = ctk.CTkFrame(main_frame, fg_color=self.colors['background'], corner_radius=0)
        api_frame.pack(fill="both", expand=True, pady=(0, 15))
        
        api_title = ctk.CTkLabel(
            api_frame,
            text="💊 약물 상세정보 (효능/효과)",
            font=ctk.CTkFont(family="맑은 고딕", size=16, weight="bold"),
            text_color=self.colors['text'],
            anchor="w"
        )
        api_title.pack(padx=15, pady=(15, 10), anchor="w")
        
        # 로딩 메시지
        loading_label = ctk.CTkLabel(
            api_frame,
            text="⏳ Gemini API로 약물 정보를 가져오는 중...\n(최대 10초 소요)",
            font=ctk.CTkFont(family="맑은 고딕", size=13),
            text_color=self.colors['text_secondary'],
            anchor="w",
            justify="left"
        )
        loading_label.pack(padx=15, pady=(0, 15), anchor="w")
        
        # API 결과를 표시할 텍스트박스
        result_textbox = ctk.CTkTextbox(
            api_frame,
            font=ctk.CTkFont(family="맑은 고딕", size=12),
            text_color=self.colors['text'],
            fg_color=self.colors['background'],
            height=300,
            wrap="word"
        )
        result_textbox.pack(padx=15, pady=(0, 15), fill="both", expand=True)
        
        # XML 원본을 표시할 텍스트박스
        xml_label = ctk.CTkLabel(
            api_frame,
            text="📄 XML 원본",
            font=ctk.CTkFont(family="맑은 고딕", size=14, weight="bold"),
            text_color=self.colors['text_secondary'],
            anchor="w"
        )
        xml_label.pack(padx=15, pady=(10, 5), anchor="w")
        
        xml_textbox = ctk.CTkTextbox(
            api_frame,
            font=ctk.CTkFont(family="맑은 고딕", size=11),
            text_color=self.colors['text_secondary'],
            fg_color=self.colors['background'],
            height=150,
            wrap="word"
        )
        xml_textbox.pack(padx=15, pady=(0, 15), fill="both", expand=True)
        
        # 닫기 버튼
        button_frame = ctk.CTkFrame(detail_window, fg_color="transparent")
        button_frame.pack(pady=(0, 15))
        
        button_text_color = "#ffffff" if self.theme_mode == "dark" else "#000000"
        
        close_btn = ctk.CTkButton(
            button_frame,
            text="닫기",
            command=detail_window.destroy,
            width=120,
            height=36,
            font=ctk.CTkFont(family="맑은 고딕", size=13),
            corner_radius=0,
            fg_color=self.colors['primary'],
            hover_color=self.colors['primary_hover'],
            text_color=button_text_color
        )
        close_btn.pack()
        
        # 백그라운드에서 Gemini API 호출
        def fetch_and_display():
            try:
                # Gemini API가 초기화되지 않은 경우
                if not self.gemini_api:
                    def show_no_api():
                        loading_label.configure(text="")
                        result_textbox.configure(state="normal")
                        result_textbox.delete("1.0", "end")
                        result_textbox.insert("1.0", "❌ Gemini API가 초기화되지 않았습니다.\n\n.env 파일에 GEMINI_API_KEY를 설정해주세요.")
                        result_textbox.configure(text_color=self.colors['text_secondary'], state="disabled")
                    self.root.after(0, show_no_api)
                    return
                
                # 약품 정보 가져오기
                if drug_data_list:
                    latest_drug = drug_data_list[-1]
                    ingredient_name = latest_drug['성분명']
                    content = latest_drug['함량']
                else:
                    ingredient_name = "정보 없음"
                    content = "정보 없음"
                
                # Gemini API 호출
                result = self.gemini_api.get_drug_efficacy(drug_name, ingredient_name, content)
                
                # UI 업데이트는 메인 스레드에서
                def update_ui():
                    loading_label.configure(text="")
                    
                    result_textbox.configure(state="normal")
                    result_textbox.delete("1.0", "end")
                    
                    xml_textbox.configure(state="normal")
                    xml_textbox.delete("1.0", "end")
                    
                    if result['error']:
                        error_text = f"❌ {result['error']}\n\n"
                        error_text += "Gemini API에서 정보를 가져올 수 없습니다.\n"
                        error_text += "나중에 다시 시도해주세요."
                        result_textbox.insert("1.0", error_text)
                        result_textbox.configure(text_color=self.colors['text_secondary'])
                        
                        # 에러가 있어도 XML이 있으면 표시
                        if result['efficacy_xml']:
                            xml_textbox.insert("1.0", result['efficacy_xml'])
                    else:
                        # XML 파싱하여 보기 좋게 표시
                        if result['efficacy_xml']:
                            parsed_text = self.gemini_api.parse_efficacy_xml(result['efficacy_xml'])
                            result_textbox.insert("1.0", parsed_text)
                            result_textbox.configure(text_color=self.colors['text'])
                            
                            # XML 원본 표시
                            xml_textbox.insert("1.0", result['efficacy_xml'])
                        else:
                            result_textbox.insert("1.0", "ℹ️ 효능/효과 정보를 찾을 수 없습니다.")
                            result_textbox.configure(text_color=self.colors['text_secondary'])
                    
                    result_textbox.configure(state="disabled")
                    xml_textbox.configure(state="disabled")
                
                # 메인 스레드에서 UI 업데이트
                self.root.after(0, update_ui)
                
            except Exception as e:
                def show_error():
                    loading_label.configure(text="")
                    result_textbox.configure(state="normal")
                    result_textbox.delete("1.0", "end")
                    result_textbox.insert("1.0", f"❌ 오류 발생: {str(e)}")
                    result_textbox.configure(text_color=self.colors['text_secondary'], state="disabled")
                self.root.after(0, show_error)
        
        # API 호출 스레드 시작
        api_thread = threading.Thread(target=fetch_and_display, daemon=True)
        api_thread.start()


def main():
    """메인 함수"""
    # 설정 파일에서 테마 모드 로드
    theme_mode = "dark"
    settings_file = "drug_settings.json"
    try:
        if os.path.exists(settings_file):
            with open(settings_file, 'r', encoding='utf-8') as f:
                settings = json.load(f)
                theme_mode = settings.get('theme_mode', 'dark')
    except:
        pass
    
    # 테마 모드 설정
    ctk.set_appearance_mode(theme_mode)
    ctk.set_default_color_theme("blue")
    
    root = ctk.CTk()
    # 배경색 설정
    bg_color = "#0d0d0d" if theme_mode == "dark" else "#f5f5f5"
    root.configure(fg_color=bg_color)
    
    app = DrugManagerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
