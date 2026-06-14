import cv2
import numpy as np

img = cv2.imread("last.png")
h, w = img.shape[:2]

gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

_, binary = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY_INV)

kernel = np.ones((3,3), np.uint8)
dilated = cv2.dilate(binary, kernel, iterations=1)

contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

bboxes = [cv2.boundingRect(c) for c in contours]

bboxes.sort(key=lambda b: b[0])

large_text_bboxes = [b for b in bboxes if b[2] > 80 and b[3] > 100]

large_text_bboxes.sort(key=lambda b: b[0])

if len(large_text_bboxes) >= 4:
    x1 = large_text_bboxes[0][0]
    y1 = min(b[1] for b in large_text_bboxes)
    x2 = max(b[0] + b[2] for b in large_text_bboxes)
    y2 = max(b[1] + b[3] for b in large_text_bboxes)

    padding = 20
    x1 = max(0, x1 - padding)
    y1 = max(0, y1 - padding)
    x2 = min(w, x2 + padding)
    y2 = min(h, y2 + padding)

    mask = np.zeros((h, w), dtype=np.uint8)

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    green_lower = np.array([35, 40, 40])
    green_upper = np.array([85, 255, 255])
    green_mask = cv2.inRange(hsv, green_lower, green_upper)

    gold_lower = np.array([10, 60, 60])
    gold_upper = np.array([35, 255, 255])
    gold_mask = cv2.inRange(hsv, gold_lower, gold_upper)

    for bbox in large_text_bboxes:
        bx, by, bw, bh = bbox
        local_green = green_mask[by:by+bh, bx:bx+bw]
        local_gold = gold_mask[by:by+bh, bx:bx+bw]
        
        if np.count_nonzero(local_green) > 0 or np.count_nonzero(local_gold) > 0:
            mask[by:by+bh, bx:bx+bw] = cv2.bitwise_or(local_green, local_gold)

    kernel = np.ones((5,5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    edges = cv2.Canny(mask, 50, 150)
    contours_final, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    final_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.drawContours(final_mask, contours_final, -1, 255, 2)

    result = np.zeros((h, w, 4), dtype=np.uint8)
    result[:, :, 3] = final_mask

    cv2.imwrite("mask.png", final_mask)
    print(f"Done. Found {len(contours_final)} contours in the center 4 characters.")
else:
    print(f"Warning: Only found {len(large_text_bboxes)} large text bounding boxes, expected 4")
