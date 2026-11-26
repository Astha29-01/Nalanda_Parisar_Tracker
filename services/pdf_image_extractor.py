import hashlib
import json
import re

from io import BytesIO
from pathlib import Path

import pandas as pd

from PIL import Image


PDF_SOURCE_FILE = Path(
    "data/raw/nalanda_parisar.pdf"
)

PROJECT_IMAGE_ROOT = Path(
    "assets/project_images"
)

EXTRACTION_STATE_FILE = Path(
    "data/processed/pdf_image_extraction_state.json"
)

SUPPORTED_IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp"
}

MINIMUM_IMAGE_WIDTH = 350
MINIMUM_IMAGE_HEIGHT = 220
MINIMUM_IMAGE_AREA = 100000


def _load_fitz():
    # PyMuPDF is only needed while extracting photos. Keep it off the normal
    # login and dashboard import path.
    import fitz

    return fitz


def normalize_project_name(value):
    normalized_value = (
        str(value)
        .strip()
        .casefold()
    )

    normalized_value = re.sub(
        r"[^a-z0-9]+",
        " ",
        normalized_value
    )

    normalized_value = re.sub(
        r"\s+",
        " ",
        normalized_value
    )

    return normalized_value.strip()


def safe_folder_name(value):
    safe_value = "".join(
        character
        if character.isalnum()
        else "_"
        for character in str(value)
    )

    safe_value = re.sub(
        r"_+",
        "_",
        safe_value
    )

    return safe_value.strip("_")


def get_project_image_directory(
    ulb,
    capacity
):
    capacity_value = pd.to_numeric(
        pd.Series([capacity]),
        errors="coerce"
    ).iloc[0]

    if pd.isna(capacity_value):
        capacity_text = safe_folder_name(
            capacity
        )
    else:
        capacity_text = str(
            int(float(capacity_value))
        )

    folder_name = (
        f"{safe_folder_name(ulb)}_"
        f"{capacity_text}"
    )

    image_directory = (
        PROJECT_IMAGE_ROOT
        / folder_name
    )

    image_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    return image_directory


def build_project_lookup(project_df):
    required_columns = {
        "division",
        "ulb",
        "seating_capacity_clean"
    }

    if not required_columns.issubset(
        project_df.columns
    ):
        return []

    lookup_df = project_df[
        [
            "division",
            "ulb",
            "seating_capacity_clean"
        ]
    ].copy()

    lookup_df["seating_capacity_clean"] = (
        pd.to_numeric(
            lookup_df[
                "seating_capacity_clean"
            ],
            errors="coerce"
        )
    )

    lookup_df = lookup_df.dropna(
        subset=[
            "ulb",
            "seating_capacity_clean"
        ]
    )

    lookup_df = lookup_df.drop_duplicates(
        subset=[
            "division",
            "ulb",
            "seating_capacity_clean"
        ]
    )

    project_lookup = []

    for _, row in lookup_df.iterrows():
        ulb = str(
            row["ulb"]
        ).strip()

        division = str(
            row["division"]
        ).strip()

        capacity = int(
            float(
                row[
                    "seating_capacity_clean"
                ]
            )
        )

        project_lookup.append(
            {
                "ulb": ulb,
                "division": division,
                "capacity": capacity,
                "normalized_ulb": (
                    normalize_project_name(ulb)
                )
            }
        )

    project_lookup.sort(
        key=lambda project: len(
            project["normalized_ulb"]
        ),
        reverse=True
    )

    return project_lookup


def get_capacity_from_page_text(
    page_text
):
    capacity_patterns = [
        r"\b(\d{3,4})\s*seats?\b",
        (
            r"\bseating\s*capacity"
            r"\s*[:\-]?\s*(\d{3,4})\b"
        ),
        (
            r"\bcapacity"
            r"\s*[:\-]?\s*(\d{3,4})\b"
        ),
        (
            r"\b(\d{3,4})"
            r"\s*seating\s*capacity\b"
        )
    ]

    for pattern in capacity_patterns:
        matches = re.findall(
            pattern,
            page_text,
            flags=re.IGNORECASE
        )

        if matches:
            return int(
                matches[-1]
            )

    return None


def identify_page_project(
    page_text,
    project_lookup
):
    normalized_page_text = (
        normalize_project_name(
            page_text
        )
    )

    detected_capacity = (
        get_capacity_from_page_text(
            page_text
        )
    )

    matched_projects = []

    for project in project_lookup:
        normalized_ulb = project[
            "normalized_ulb"
        ]

        ulb_pattern = (
            r"\b"
            + re.escape(normalized_ulb)
            + r"\b"
        )

        if re.search(
            ulb_pattern,
            normalized_page_text
        ):
            matched_projects.append(
                project
            )

    if not matched_projects:
        return None

    if detected_capacity is not None:
        capacity_matches = [
            project
            for project in matched_projects
            if project["capacity"]
            == detected_capacity
        ]

        if capacity_matches:
            return capacity_matches[0]

    unique_projects = {
        (
            project["division"],
            project["ulb"],
            project["capacity"]
        )
        for project in matched_projects
    }

    if len(unique_projects) == 1:
        return matched_projects[0]

    return None


def calculate_image_hash(image_bytes):
    return hashlib.sha256(
        image_bytes
    ).hexdigest()


def get_existing_image_hashes(
    image_directory
):
    existing_hashes = set()

    if not image_directory.exists():
        return existing_hashes

    for image_path in (
        image_directory.iterdir()
    ):
        if not image_path.is_file():
            continue

        if (
            image_path.suffix.lower()
            not in SUPPORTED_IMAGE_EXTENSIONS
        ):
            continue

        try:
            existing_hashes.add(
                calculate_image_hash(
                    image_path.read_bytes()
                )
            )
        except OSError:
            continue

    return existing_hashes


def convert_image_to_png(
    image_bytes
):
    with Image.open(
        BytesIO(image_bytes)
    ) as image:
        converted_image = image.convert(
            "RGB"
        )

        output_buffer = BytesIO()

        converted_image.save(
            output_buffer,
            format="PNG",
            optimize=True
        )

        return output_buffer.getvalue()


def inspect_image(
    image_bytes
):
    try:
        with Image.open(
            BytesIO(image_bytes)
        ) as image:
            width, height = image.size

            return {
                "width": width,
                "height": height,
                "area": width * height,
                "format": (
                    image.format
                    or "PNG"
                ).lower()
            }

    except Exception:
        return None


def image_is_large_enough(
    image_details
):
    if image_details is None:
        return False

    return (
        image_details["width"]
        >= MINIMUM_IMAGE_WIDTH
        and image_details["height"]
        >= MINIMUM_IMAGE_HEIGHT
        and image_details["area"]
        >= MINIMUM_IMAGE_AREA
    )

def looks_like_project_photo(
    image_bytes
):
    try:
        with Image.open(
            BytesIO(image_bytes)
        ) as image:
            image = image.convert(
                "RGB"
            )

            width, height = image.size

            if (
                width < 500
                or height < 250
            ):
                return False

            aspect_ratio = (
                width / height
            )

            if not (
                1.35
                <= aspect_ratio
                <= 2.6
            ):
                return False

            grayscale_image = (
                image.convert("L")
            )

            grayscale_values = list(
                grayscale_image.getdata()
            )

            if not grayscale_values:
                return False

            total_pixels = len(
                grayscale_values
            )

            dark_pixel_ratio = (
                sum(
                    pixel < 20
                    for pixel
                    in grayscale_values
                )
                / total_pixels
            )

            bright_pixel_ratio = (
                sum(
                    pixel > 245
                    for pixel
                    in grayscale_values
                )
                / total_pixels
            )

            if dark_pixel_ratio > 0.70:
                return False

            if bright_pixel_ratio > 0.92:
                return False

            return True

    except (
        OSError,
        ValueError,
        TypeError
    ):
        return False
    
def extract_embedded_images_from_page(
    document,
    page,
    page_number,
    project,
    extraction_summary
):
    fitz = _load_fitz()
    image_directory = (
        get_project_image_directory(
            project["ulb"],
            project["capacity"]
        )
    )

    existing_hashes = get_existing_image_hashes(
        image_directory
    )

    try:
        image_information = page.get_image_info(
            xrefs=True
        )
    except Exception:
        image_information = []

    landscape_candidates = []

    for image_info in image_information:
        image_bbox = image_info.get(
            "bbox"
        )

        if not image_bbox:
            continue

        image_rectangle = fitz.Rect(
            image_bbox
        )

        rectangle_width = (
            image_rectangle.width
        )

        rectangle_height = (
            image_rectangle.height
        )

        if (
            rectangle_width <= 0
            or rectangle_height <= 0
        ):
            continue

        aspect_ratio = (
            rectangle_width
            / rectangle_height
        )

        rectangle_area = (
            rectangle_width
            * rectangle_height
        )

        # Project photos in this PDF are
        # displayed as wide landscape images.
        if (
            rectangle_width >= 250
            and rectangle_height >= 150
            and aspect_ratio >= 1.35
            and rectangle_area >= 50000
        ):
            landscape_candidates.append(
                {
                    "rectangle": (
                        image_rectangle
                    ),
                    "area": rectangle_area,
                    "aspect_ratio": (
                        aspect_ratio
                    )
                }
            )

    if not landscape_candidates:
        return 0

    # Use the largest displayed landscape
    # image on the project page.
    selected_candidate = max(
        landscape_candidates,
        key=lambda candidate:
        candidate["area"]
    )

    image_rectangle = selected_candidate[
        "rectangle"
    ]

    try:
        render_scale = 2.5

        image_pixmap = page.get_pixmap(
            matrix=fitz.Matrix(
                render_scale,
                render_scale
            ),
            clip=image_rectangle,
            alpha=False
        )

        image_bytes = image_pixmap.tobytes(
            "png"
        )

    except Exception:
        extraction_summary[
            "failed_images"
        ] += 1

        return 0

    image_details = inspect_image(
        image_bytes
    )

    if image_details is None:
        extraction_summary[
            "failed_images"
        ] += 1

        return 0

    extracted_aspect_ratio = (
        image_details["width"]
        / image_details["height"]
    )

    if extracted_aspect_ratio < 1.35:
        extraction_summary[
            "non_photo_images_skipped"
        ] += 1

        return 0

    if not looks_like_project_photo(
        image_bytes
    ):
        extraction_summary[
            "non_photo_images_skipped"
        ] += 1

        return 0

    image_hash = calculate_image_hash(
        image_bytes
    )

    if image_hash in existing_hashes:
        extraction_summary[
            "duplicate_images_skipped"
        ] += 1

        return 0

    image_name = (
        f"pdf_page_{page_number:03d}_"
        "exact_displayed_photo.png"
    )

    image_path = (
        image_directory
        / image_name
    )

    try:
        image_path.write_bytes(
            image_bytes
        )
    except OSError:
        extraction_summary[
            "failed_images"
        ] += 1

        return 0

    extraction_summary[
        "extracted_images"
    ] += 1

    return 1



def render_page_as_fallback_image(
    page,
    page_number,
    project,
    extraction_summary
):
    fitz = _load_fitz()
    image_directory = (
        get_project_image_directory(
            project["ulb"],
            project["capacity"]
        )
    )

    fallback_name = (
        f"pdf_page_{page_number:03d}_"
        "render.png"
    )

    fallback_path = (
        image_directory
        / fallback_name
    )

    if fallback_path.exists():
        return

    try:
        page_pixmap = page.get_pixmap(
            matrix=fitz.Matrix(
                1.8,
                1.8
            ),
            alpha=False
        )

        fallback_path.write_bytes(
            page_pixmap.tobytes(
                "png"
            )
        )

        extraction_summary[
            "rendered_page_fallbacks"
        ] += 1

    except Exception:
        extraction_summary[
            "failed_images"
        ] += 1


def extract_project_images_from_pdf(
    project_df,
    pdf_path=PDF_SOURCE_FILE
):
    fitz = _load_fitz()
    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        return {
            "status": "missing",
            "message": (
                "PDF source file was not found: "
                f"{pdf_path}"
            ),
            "extracted_images": 0
        }

    project_lookup = build_project_lookup(
        project_df
    )

    if not project_lookup:
        return {
            "status": "error",
            "message": (
                "Project lookup could not be "
                "created from the data."
            ),
            "extracted_images": 0
        }

    PROJECT_IMAGE_ROOT.mkdir(
        parents=True,
        exist_ok=True
    )

    extraction_summary = {
        "status": "success",
        "pdf_file": str(pdf_path),
        "total_pages": 0,
        "mapped_pages": 0,
        "unmapped_pages": 0,
        "extracted_images": 0,
        "small_images_skipped": 0,
        "non_photo_images_skipped": 0,
        "duplicate_images_skipped": 0,
        "rendered_page_fallbacks": 0,
        "failed_images": 0
    }

    document = fitz.open(
        str(pdf_path)
    )

    try:
        extraction_summary[
            "total_pages"
        ] = document.page_count

        last_identified_project = None

        for page_index in range(
            document.page_count
        ):
            page_number = page_index + 1

            try:
                page = document.load_page(
                    page_index
                )

                page_text_value = page.get_text(
                    "text"
                )

                page_text = (
                    page_text_value
                    if isinstance(
                        page_text_value,
                        str
                    )
                    else ""
                )

                project = identify_page_project(
                    page_text,
                    project_lookup
                )

                if project is not None:
                    last_identified_project = (
                        project
                    )

                elif (
                    last_identified_project
                    is not None
                ):
                    project = (
                        last_identified_project
                    )

                if project is None:
                    extraction_summary[
                        "unmapped_pages"
                    ] += 1

                    continue

                extraction_summary[
                    "mapped_pages"
                ] += 1

                try:
                    extracted_on_page = (
                        extract_embedded_images_from_page(
                            document=document,
                            page=page,
                            page_number=page_number,
                            project=project,
                            extraction_summary=(
                                extraction_summary
                            )
                        )
                    )

                except Exception as error:
                    extraction_summary[
                        "failed_images"
                    ] += 1

                    print(
                        "Image extraction failed "
                        f"on page {page_number}: "
                        f"{error}"
                    )

                    extracted_on_page = 0

                if extracted_on_page == 0:
                    try:
                        render_page_as_fallback_image(
                            page=page,
                            page_number=page_number,
                            project=project,
                            extraction_summary=(
                                extraction_summary
                            )
                        )

                    except Exception as error:
                        extraction_summary[
                            "failed_images"
                        ] += 1

                        print(
                            "Page fallback failed "
                            f"on page {page_number}: "
                            f"{error}"
                        )

            except Exception as error:
                extraction_summary[
                    "failed_images"
                ] += 1

                print(
                    "PDF page processing failed "
                    f"on page {page_number}: "
                    f"{error}"
                )

                continue

    finally:
        document.close()

    extraction_summary["message"] = (
        f'{extraction_summary["extracted_images"]} '
        "displayed PDF images extracted and "
        f'{extraction_summary["rendered_page_fallbacks"]} '
        "page fallback images created."
    )

    return extraction_summary


def get_file_signature(file_path):
    file_path = Path(
        file_path
    )

    if not file_path.exists():
        return None

    file_stats = file_path.stat()

    return {
        "modified_time": (
            file_stats.st_mtime_ns
        ),
        "size": file_stats.st_size
    }


def load_extraction_state():
    if not EXTRACTION_STATE_FILE.exists():
        return {}

    try:
        state_text = (
            EXTRACTION_STATE_FILE
            .read_text(
                encoding="utf-8"
            )
        )

        return json.loads(
            state_text
        )

    except (
        OSError,
        json.JSONDecodeError
    ):
        return {}


def save_extraction_state(state):
    EXTRACTION_STATE_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    EXTRACTION_STATE_FILE.write_text(
        json.dumps(
            state,
            indent=2
        ),
        encoding="utf-8"
    )


def extract_pdf_images_if_updated(
    project_df,
    pdf_path=PDF_SOURCE_FILE
):
    fitz = _load_fitz()
    pdf_path = Path(
        pdf_path
    )

    current_signature = (
        get_file_signature(
            pdf_path
        )
    )

    if current_signature is None:
        return {
            "status": "missing",
            "extracted_images": 0,
            "message": (
                "PDF source file was not found."
            )
        }

    previous_state = (
        load_extraction_state()
    )

    previous_signature = (
        previous_state.get(
            "pdf_signature"
        )
    )

    if (
        previous_signature
        == current_signature
    ):
        return {
            "status": "unchanged",
            "extracted_images": 0,
            "message": (
                "PDF file has not changed."
            )
        }

    extraction_result = (
        extract_project_images_from_pdf(
            project_df=project_df,
            pdf_path=pdf_path
        )
    )

    if (
        extraction_result.get(
            "status"
        )
        == "success"
    ):
        save_extraction_state(
            {
                "pdf_signature": (
                    current_signature
                ),
                "pdf_file": str(
                    pdf_path
                ),
                "last_result": (
                    extraction_result
                )
            }
        )

    return extraction_result
