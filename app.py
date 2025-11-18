import os
import requests
import streamlit as st
from openai import OpenAI

# -----------------------------
# OpenAI 클라이언트 설정
# -----------------------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)


# -----------------------------
# MET Museum API 헬퍼 함수
# -----------------------------
BASE_URL = "https://collectionapi.metmuseum.org/public/collection/v1"


@st.cache_data(show_spinner=False)
def search_met_artworks(query: str, has_images: bool = True, max_results: int = 30):
    """
    키워드로 MET Museum 작품 검색
    """
    params = {
        "q": query,
        "hasImages": "true" if has_images else "false",
    }
    resp = requests.get(f"{BASE_URL}/search", params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    object_ids = data.get("objectIDs") or []
    return object_ids[:max_results], data.get("total", 0)


@st.cache_data(show_spinner=False)
def get_met_object(object_id: int):
    """
    특정 objectID에 대한 작품 상세 정보 가져오기
    """
    resp = requests.get(f"{BASE_URL}/objects/{object_id}", timeout=10)
    resp.raise_for_status()
    return resp.json()


# -----------------------------
# AI Curator 설명 생성 함수
# -----------------------------
def generate_curator_comment(artwork: dict, language: str = "ko") -> str:
    """
    작품 메타데이터를 기반으로 전문 큐레이터 스타일 해설 생성
    """
    title = artwork.get("title", "Unknown Title")
    artist = artwork.get("artistDisplayName", "Unknown Artist")
    artist_bio = artwork.get("artistDisplayBio", "")
    year = artwork.get("objectDate", "Unknown Date")
    medium = artwork.get("medium", "")
    culture = artwork.get("culture", "")
    department = artwork.get("department", "")
    period = artwork.get("period", "")
    classification = artwork.get("classification", "")

    info_str = f"""
제목: {title}
작가: {artist}
작가 정보: {artist_bio}
제작 연도/시기: {year}
재료/기법: {medium}
문화/지역: {culture}
소속 부서: {department}
시대/양식: {period}
분류: {classification}
"""

    if language == "ko":
        user_prompt = f"""
당신은 뉴욕 메트로폴리탄 미술관(MET)의 전문 큐레이터입니다.

아래 작품 정보를 바탕으로,
1) 작품의 주요 특징과 볼거리
2) 역사적·문화적 맥락
3) 작가의 스타일과 이 작품에서 드러나는 특징
4) 일반 관람객이 주목하면 좋을 포인트

를 중심으로, 자연스러운 한국어로 2~3단락 정도의 해설을 작성해 주세요.
너무 어려운 미술사 용어보다는, 관람객이 전시장에서 오디오 가이드를 들을 때 듣는 느낌이면 좋겠습니다.

[작품 정보]
{info_str}
"""
    else:
        user_prompt = f"""
You are a professional curator at The Metropolitan Museum of Art in New York.

Using the artwork information below, write a 2–3 paragraph explanation that:
1) Highlights the key visual features of the work
2) Explains its historical and cultural context
3) Describes the artist's style and how it appears in this piece
4) Suggests what a general visitor should pay attention to when viewing it

Use clear, engaging language suitable for a museum audio guide.

[Artwork Info]
{info_str}
"""

    response = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[
            {
                "role": "system",
                "content": "You are a highly knowledgeable and friendly museum curator. Explain artworks in a way that is accurate but easy for non-experts to enjoy."
            },
            {
                "role": "user",
                "content": user_prompt
            },
        ],
        temperature=0.7,
    )

    return response.choices[0].message.content.strip()


# -----------------------------
# Streamlit UI
# -----------------------------
def main():
    st.set_page_config(
        page_title="AI Museum Curator",
        page_icon="🎨",
        layout="wide",
    )

    st.title("🎨 AI Museum Curator")
    st.write("MET Museum Open API + OpenAI 모델을 활용한 **AI 큐레이터 데모**입니다.")

    st.sidebar.header("🔍 작품 검색 옵션")

    query = st.sidebar.text_input(
        "검색 키워드 (예: van gogh, Monet, sunflowers, landscape 등)",
        value="van gogh"
    )
    max_results = st.sidebar.slider(
        "검색 후 고려할 최대 작품 수",
        min_value=5, max_value=50, value=20, step=5
    )
    language = st.sidebar.selectbox("해설 언어", ["한국어", "English"])
    generate_button = st.sidebar.button("작품 불러오기")

    if "artwork_ids" not in st.session_state:
        st.session_state.artwork_ids = []
    if "current_idx" not in st.session_state:
        st.session_state.current_idx = 0

    if generate_button:
        with st.spinner("MET Museum에서 작품을 검색 중입니다..."):
            try:
                ids, total = search_met_artworks(
                    query=query,
                    has_images=True,
                    max_results=max_results
                )
                if not ids:
                    st.error("이미지가 있는 작품을 찾지 못했습니다. 검색어를 바꿔보세요.")
                else:
                    st.session_state.artwork_ids = ids
                    st.session_state.current_idx = 0
                    st.success(f"검색 결과: 총 {total}개 중 {len(ids)}개를 가져왔습니다.")
            except Exception as e:
                st.error(f"검색 중 오류가 발생했습니다: {e}")

    if st.session_state.artwork_ids:
        col1, col2 = st.columns([1, 1])

        with col1:
            st.subheader("🖼 작품 정보")

            idx = st.slider(
                "현재 작품 번호",
                min_value=0,
                max_value=len(st.session_state.artwork_ids) - 1,
                value=st.session_state.current_idx,
            )
            st.session_state.current_idx = idx

            object_id = st.session_state.artwork_ids[st.session_state.current_idx]

            try:
                artwork = get_met_object(object_id)
            except Exception as e:
                st.error(f"작품 정보를 불러오는 중 오류 발생: {e}")
                return

            title = artwork.get("title", "Unknown Title")
            artist = artwork.get("artistDisplayName", "Unknown Artist")
            year = artwork.get("objectDate", "Unknown Date")
            department = artwork.get("department", "")
            medium = artwork.get("medium", "")
            dimensions = artwork.get("dimensions", "")
            culture = artwork.get("culture", "")
            image_url = artwork.get("primaryImage") or artwork.get("primaryImageSmall")

            st.markdown(f"### {title}")
            st.write(f"**작가(Artist)**: {artist or 'Unknown'}")
            st.write(f"**연도/시기(Date)**: {year}")
            if culture:
                st.write(f"**문화/지역(Culture)**: {culture}")
            if department:
                st.write(f"**부서(Department)**: {department}")
            if medium:
                st.write(f"**재료/기법(Medium)**: {medium}")
            if dimensions:
                st.write(f"**크기(Dimensions)**: {dimensions}")

            if image_url:
                st.image(image_url, use_column_width=True)
            else:
                st.info("이미지가 없는 작품입니다.")

            st.caption(f"MET Object ID: {object_id}")

        with col2:
            st.subheader("🗣️ AI 큐레이터 해설")

            if st.button("이 작품에 대한 해설 생성하기"):
                with st.spinner("AI 큐레이터가 작품을 해설 중입니다..."):
                    try:
                        lang_code = "ko" if language == "한국어" else "en"
                        explanation = generate_curator_comment(
                            artwork,
                            language=lang_code
                        )
                        st.markdown(explanation)
                    except Exception as e:
                        st.error(f"해설 생성 중 오류가 발생했습니다: {e}")
            else:
                st.info("오른쪽 버튼을 눌러 AI 해설을 생성해 보세요.")
    else:
        st.info("왼쪽 사이드바에서 검색어를 입력하고 **작품 불러오기** 버튼을 눌러주세요.")


if __name__ == "__main__":
    main()
